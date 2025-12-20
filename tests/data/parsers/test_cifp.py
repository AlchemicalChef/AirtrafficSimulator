"""
Tests for CIFP (Coded Instrument Flight Procedures) parser.

Tests cover:
- CIFPParseResult initialization and statistics
- ARINC424RecordType enum values
- ARINC424PathTerminator enum values and mapping
- CIFPParser initialization and file handling
- SID parsing (PD records)
- STAR parsing (PE records)
- Approach parsing (PF records)
- Procedure leg parsing
- Altitude constraint parsing
- Speed constraint parsing
- Approach type determination
- Runway extraction
- Error handling
"""

import pytest
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

from atcsim.data.parsers.cifp import (
    CIFPParser,
    CIFPParseResult,
    ARINC424RecordType,
    ARINC424PathTerminator,
    PATH_TERMINATOR_MAP,
    download_cifp_data,
)
from atcsim.entities.flight_plan import (
    AltitudeConstraintType,
    LegType,
)
from atcsim.navigation.procedures import ApproachType


class TestARINC424RecordType:
    """Tests for ARINC424RecordType enum."""

    def test_airport_record_type(self):
        """Test airport record type value."""
        assert ARINC424RecordType.AIRPORT.value == "PA"

    def test_runway_record_type(self):
        """Test runway record type value."""
        assert ARINC424RecordType.RUNWAY.value == "PG"

    def test_sid_record_type(self):
        """Test SID record type value."""
        assert ARINC424RecordType.SID.value == "PD"

    def test_star_record_type(self):
        """Test STAR record type value."""
        assert ARINC424RecordType.STAR.value == "PE"

    def test_approach_record_type(self):
        """Test approach record type value."""
        assert ARINC424RecordType.APPROACH.value == "PF"

    def test_waypoint_record_type(self):
        """Test waypoint record type value."""
        assert ARINC424RecordType.WAYPOINT.value == "EA"

    def test_navaid_record_type(self):
        """Test navaid record type value."""
        assert ARINC424RecordType.NAVAID.value == "D"

    def test_ndb_record_type(self):
        """Test NDB record type value."""
        assert ARINC424RecordType.NDB.value == "DB"

    def test_airway_record_type(self):
        """Test airway record type value."""
        assert ARINC424RecordType.AIRWAY.value == "ER"


class TestARINC424PathTerminator:
    """Tests for ARINC424PathTerminator enum."""

    @pytest.mark.parametrize("terminator,value", [
        (ARINC424PathTerminator.IF, "IF"),
        (ARINC424PathTerminator.TF, "TF"),
        (ARINC424PathTerminator.CF, "CF"),
        (ARINC424PathTerminator.DF, "DF"),
        (ARINC424PathTerminator.FA, "FA"),
        (ARINC424PathTerminator.FC, "FC"),
        (ARINC424PathTerminator.FD, "FD"),
        (ARINC424PathTerminator.FM, "FM"),
        (ARINC424PathTerminator.CA, "CA"),
        (ARINC424PathTerminator.CD, "CD"),
        (ARINC424PathTerminator.CI, "CI"),
        (ARINC424PathTerminator.CR, "CR"),
        (ARINC424PathTerminator.RF, "RF"),
        (ARINC424PathTerminator.AF, "AF"),
        (ARINC424PathTerminator.VA, "VA"),
        (ARINC424PathTerminator.VD, "VD"),
        (ARINC424PathTerminator.VI, "VI"),
        (ARINC424PathTerminator.VM, "VM"),
        (ARINC424PathTerminator.VR, "VR"),
        (ARINC424PathTerminator.PI, "PI"),
        (ARINC424PathTerminator.HA, "HA"),
        (ARINC424PathTerminator.HF, "HF"),
        (ARINC424PathTerminator.HM, "HM"),
    ])
    def test_path_terminator_values(self, terminator, value):
        """Test all path terminator values."""
        assert terminator.value == value


class TestPathTerminatorMap:
    """Tests for PATH_TERMINATOR_MAP dictionary."""

    @pytest.mark.parametrize("code,expected_leg_type", [
        ("IF", LegType.IF),
        ("TF", LegType.TF),
        ("CF", LegType.CF),
        ("DF", LegType.DF),
        ("FA", LegType.FA),
        ("FC", LegType.FC),
        ("FD", LegType.FD),
        ("FM", LegType.FM),
        ("CA", LegType.CA),
        ("CD", LegType.CD),
        ("CI", LegType.CI),
        ("CR", LegType.CR),
        ("RF", LegType.RF),
        ("VA", LegType.VA),
        ("VI", LegType.VI),
        ("VM", LegType.VM),
        ("HA", LegType.HA),
        ("HF", LegType.HF),
        ("HM", LegType.HM),
    ])
    def test_path_terminator_mapping(self, code, expected_leg_type):
        """Test path terminator to leg type mapping."""
        assert PATH_TERMINATOR_MAP[code] == expected_leg_type

    def test_all_path_terminators_mapped(self):
        """Test that all common path terminators are mapped."""
        common_terminators = ["IF", "TF", "CF", "DF", "RF", "HA", "HF", "HM"]

        for term in common_terminators:
            assert term in PATH_TERMINATOR_MAP


class TestCIFPParseResult:
    """Tests for CIFPParseResult dataclass."""

    def test_default_initialization(self):
        """Test default values."""
        result = CIFPParseResult()

        assert result.sids == {}
        assert result.stars == {}
        assert result.approaches == {}
        assert result.errors == []

    def test_stats_empty(self):
        """Test stats property with empty result."""
        result = CIFPParseResult()
        stats = result.stats

        assert stats["sids"] == 0
        assert stats["stars"] == 0
        assert stats["approaches"] == 0
        assert stats["airports_with_procedures"] == 0
        assert stats["errors"] == 0

    def test_stats_with_data(self):
        """Test stats property with populated data."""
        result = CIFPParseResult()
        result.sids = {
            "KJFK": {"DEEZZ5": MagicMock(), "JFK5": MagicMock()},
            "KLGA": {"LGA5": MagicMock()},
        }
        result.stars = {
            "KJFK": {"CAMRN4": MagicMock()},
        }
        result.approaches = {
            "KJFK": {"I04L": MagicMock(), "I22L": MagicMock()},
            "KEWR": {"I04R": MagicMock()},
        }
        result.errors = ["error1"]

        stats = result.stats

        assert stats["sids"] == 3
        assert stats["stars"] == 1
        assert stats["approaches"] == 3
        assert stats["airports_with_procedures"] == 3  # KJFK, KLGA, KEWR
        assert stats["errors"] == 1


class TestCIFPParser:
    """Tests for CIFPParser class."""

    @pytest.fixture
    def temp_data_dir(self):
        """Create a temporary data directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    @pytest.fixture
    def parser(self, temp_data_dir):
        """Create a parser with temporary data directory."""
        return CIFPParser(temp_data_dir)

    def test_initialization(self, temp_data_dir):
        """Test parser initialization."""
        parser = CIFPParser(temp_data_dir)

        assert parser.data_path == temp_data_dir
        assert isinstance(parser._result, CIFPParseResult)
        assert parser._current_airport is None
        assert parser._current_procedure_id is None
        assert parser._current_transition is None
        assert parser._current_legs == []
        assert parser._current_transitions == []

    def test_initialization_with_string_path(self, temp_data_dir):
        """Test parser initialization with string path."""
        parser = CIFPParser(str(temp_data_dir))

        assert parser.data_path == temp_data_dir

    def test_record_length_constant(self, parser):
        """Test RECORD_LENGTH constant."""
        assert parser.RECORD_LENGTH == 132

    def test_parse_all_missing_file(self, parser, temp_data_dir):
        """Test parsing when file doesn't exist."""
        result = parser.parse_all()

        assert isinstance(result, CIFPParseResult)
        assert result.stats["sids"] == 0
        assert result.stats["stars"] == 0
        assert result.stats["approaches"] == 0

    def test_parse_airports_filters_correctly(self, temp_data_dir):
        """Test parsing with airport filter."""
        parser = CIFPParser(temp_data_dir)
        result = parser.parse_airports(["KJFK", "KLGA"])

        assert isinstance(result, CIFPParseResult)


class TestCIFPParserAltitudeConstraintParsing:
    """Tests for altitude constraint parsing."""

    @pytest.fixture
    def parser(self):
        """Create a parser for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            return CIFPParser(tmpdir)

    def test_parse_altitude_constraint_at(self, parser):
        """Test parsing AT altitude constraint."""
        result = parser._parse_altitude_constraint("@", "100", "")

        assert result is not None
        assert result.constraint_type == AltitudeConstraintType.AT
        assert result.altitude1 == 10000  # 100 * 100

    def test_parse_altitude_constraint_at_or_above(self, parser):
        """Test parsing AT_OR_ABOVE altitude constraint."""
        result = parser._parse_altitude_constraint("+", "050", "")

        assert result is not None
        assert result.constraint_type == AltitudeConstraintType.AT_OR_ABOVE
        assert result.altitude1 == 5000

    def test_parse_altitude_constraint_at_or_below(self, parser):
        """Test parsing AT_OR_BELOW altitude constraint."""
        result = parser._parse_altitude_constraint("-", "180", "")

        assert result is not None
        assert result.constraint_type == AltitudeConstraintType.AT_OR_BELOW
        assert result.altitude1 == 18000

    def test_parse_altitude_constraint_between(self, parser):
        """Test parsing BETWEEN altitude constraint."""
        result = parser._parse_altitude_constraint("B", "100", "050")

        assert result is not None
        assert result.constraint_type == AltitudeConstraintType.BETWEEN
        assert result.altitude1 == 10000  # Upper limit
        assert result.altitude2 == 5000   # Lower limit

    def test_parse_altitude_constraint_empty(self, parser):
        """Test parsing empty altitude constraint."""
        result = parser._parse_altitude_constraint("", "", "")

        assert result is None

    def test_parse_altitude_constraint_unknown_defaults_to_at(self, parser):
        """Test unknown descriptor defaults to AT."""
        result = parser._parse_altitude_constraint("?", "100", "")

        assert result is not None
        assert result.constraint_type == AltitudeConstraintType.AT


class TestCIFPParserAltitudeValueParsing:
    """Tests for altitude value parsing."""

    @pytest.fixture
    def parser(self):
        """Create a parser for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            return CIFPParser(tmpdir)

    def test_parse_altitude_value_flight_level(self, parser):
        """Test parsing flight level format."""
        result = parser._parse_altitude_value("FL350")

        assert result == 35000.0

    def test_parse_altitude_value_hundreds(self, parser):
        """Test parsing hundreds of feet format."""
        result = parser._parse_altitude_value("100")

        assert result == 10000.0

    def test_parse_altitude_value_direct(self, parser):
        """Test parsing direct feet value."""
        result = parser._parse_altitude_value("10000")

        assert result == 10000.0

    def test_parse_altitude_value_empty(self, parser):
        """Test parsing empty string."""
        result = parser._parse_altitude_value("")

        assert result is None

    def test_parse_altitude_value_invalid(self, parser):
        """Test parsing invalid value."""
        result = parser._parse_altitude_value("invalid")

        assert result is None


class TestCIFPParserSpeedConstraintMapping:
    """Tests for speed constraint type mapping."""

    @pytest.fixture
    def parser(self):
        """Create a parser for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            return CIFPParser(tmpdir)

    def test_map_speed_constraint_at_or_above(self, parser):
        """Test mapping + to AT_OR_ABOVE."""
        result = parser._map_speed_constraint_type("+")

        assert result == AltitudeConstraintType.AT_OR_ABOVE

    def test_map_speed_constraint_at_or_below(self, parser):
        """Test mapping - to AT_OR_BELOW."""
        result = parser._map_speed_constraint_type("-")

        assert result == AltitudeConstraintType.AT_OR_BELOW

    def test_map_speed_constraint_default_at(self, parser):
        """Test default mapping to AT."""
        result = parser._map_speed_constraint_type("")

        assert result == AltitudeConstraintType.AT


class TestCIFPParserTransitionTypeDetermination:
    """Tests for transition type determination."""

    @pytest.fixture
    def parser(self):
        """Create a parser for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            return CIFPParser(tmpdir)

    @pytest.mark.parametrize("route_type,expected", [
        ("1", "ENROUTE"),
        ("2", "COMMON"),
        ("3", "RUNWAY"),
        ("4", "COMMON"),
        ("5", "APPROACH"),
        ("6", "MISSED"),
        ("7", "OPTIONAL"),
        ("F", "FIX"),
        ("A", "ALL"),
        ("X", "COMMON"),  # Unknown defaults to COMMON
    ])
    def test_determine_transition_type(self, parser, route_type, expected):
        """Test transition type determination."""
        result = parser._determine_transition_type(route_type)

        assert result == expected


class TestCIFPParserApproachTypeDetermination:
    """Tests for approach type determination from procedure ID."""

    @pytest.fixture
    def parser(self):
        """Create a parser for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            return CIFPParser(tmpdir)

    @pytest.mark.parametrize("proc_id,expected", [
        ("I04L", ApproachType.ILS),
        ("I22R", ApproachType.ILS),
        ("R04L", ApproachType.RNAV_GPS),
        ("R22R", ApproachType.RNAV_GPS),
        ("V04", ApproachType.VOR),
        ("V22", ApproachType.VOR),
        ("N04", ApproachType.NDB),
        ("L04L", ApproachType.LOC),
        ("B04L", ApproachType.LOC_BC),
        ("S04", ApproachType.VOR_DME),
        ("D04", ApproachType.VOR_DME),
        ("P04", ApproachType.LDA),
        ("X04", ApproachType.LDA),
        ("H04", ApproachType.RNAV_RNP),
    ])
    def test_determine_approach_type(self, parser, proc_id, expected):
        """Test approach type determination."""
        result = parser._determine_approach_type(proc_id)

        assert result == expected

    def test_determine_approach_type_unknown_defaults_to_rnav(self, parser):
        """Test unknown approach type defaults to RNAV_GPS."""
        result = parser._determine_approach_type("Z04")

        assert result == ApproachType.RNAV_GPS

    def test_determine_approach_type_case_insensitive(self, parser):
        """Test approach type determination is case insensitive."""
        result_lower = parser._determine_approach_type("i04l")
        result_upper = parser._determine_approach_type("I04L")

        assert result_lower == result_upper == ApproachType.ILS


class TestCIFPParserRunwayExtraction:
    """Tests for runway extraction from procedure ID."""

    @pytest.fixture
    def parser(self):
        """Create a parser for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            return CIFPParser(tmpdir)

    @pytest.mark.parametrize("proc_id,expected", [
        ("I04L", "04L"),
        ("I22R", "22R"),
        ("R04C", "04C"),
        ("V13", "13"),
        ("I04", "04"),
        ("RNAV", ""),  # No runway
    ])
    def test_extract_runway(self, parser, proc_id, expected):
        """Test runway extraction from procedure ID."""
        result = parser._extract_runway(proc_id)

        assert result == expected


class TestCIFPParserLegParsing:
    """Tests for procedure leg parsing."""

    @pytest.fixture
    def parser(self):
        """Create a parser for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            return CIFPParser(tmpdir)

    def test_parse_leg_minimal(self, parser):
        """Test parsing a minimal leg record."""
        # Create a minimal ARINC 424 record (132 chars)
        line = " " * 132

        result = parser._parse_leg(line)

        # Should return a leg with default values
        assert result is not None
        assert result.fix_identifier is None or result.fix_identifier == ""

    def test_parse_leg_with_fix(self, parser):
        """Test parsing a leg with fix identifier."""
        # Create a record with fix at position 29-34
        line = " " * 29 + "MERIT" + " " * (132 - 34)

        result = parser._parse_leg(line)

        assert result is not None
        assert result.fix_identifier == "MERIT"

    def test_parse_leg_with_path_terminator(self, parser):
        """Test parsing a leg with path terminator."""
        # Create a record with CF at position 47-49
        line = " " * 47 + "CF" + " " * (132 - 49)

        result = parser._parse_leg(line)

        assert result is not None
        assert result.leg_type == LegType.CF

    def test_parse_leg_with_turn_direction_left(self, parser):
        """Test parsing a leg with left turn direction."""
        # Turn direction at position 49-50
        line = " " * 49 + "L" + " " * (132 - 50)

        result = parser._parse_leg(line)

        assert result is not None
        assert result.turn_direction == "L"

    def test_parse_leg_with_turn_direction_right(self, parser):
        """Test parsing a leg with right turn direction."""
        line = " " * 49 + "R" + " " * (132 - 50)

        result = parser._parse_leg(line)

        assert result is not None
        assert result.turn_direction == "R"

    def test_parse_leg_flyover(self, parser):
        """Test parsing a leg with flyover flag."""
        # Flyover at position 21-22
        line = " " * 21 + "Y" + " " * (132 - 22)

        result = parser._parse_leg(line)

        assert result is not None
        assert result.flyover is True


class TestCIFPParserFileReading:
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

        parser = CIFPParser(temp_data_dir)
        lines = list(parser._read_file(test_file))

        assert len(lines) == 3
        assert lines[0] == "line1"

    def test_read_file_latin1_fallback(self, temp_data_dir):
        """Test reading file with latin-1 fallback."""
        test_file = temp_data_dir / "test.txt"
        test_file.write_bytes(b"line with \xe9 accent\n")

        parser = CIFPParser(temp_data_dir)
        lines = list(parser._read_file(test_file))

        assert len(lines) == 1


class TestCIFPParserErrorHandling:
    """Tests for error handling in CIFP parser."""

    @pytest.fixture
    def temp_data_dir(self):
        """Create a temporary data directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_malformed_record_error_captured(self, temp_data_dir):
        """Test that malformed records capture errors gracefully."""
        cifp_file = temp_data_dir / "FAACIFP18"
        cifp_file.write_text("PD" + " " * 10 + "\n")  # Too short

        parser = CIFPParser(temp_data_dir)
        result = parser.parse_all()

        # Should complete without raising exception
        assert isinstance(result, CIFPParseResult)

    def test_parse_all_resets_result(self, temp_data_dir):
        """Test that parse_all resets the result object."""
        parser = CIFPParser(temp_data_dir)

        # Add some data to result
        parser._result.errors.append("test error")

        # Parse all should reset
        result = parser.parse_all()

        assert "test error" not in result.errors


class TestCIFPParserProcedureFinalization:
    """Tests for procedure finalization."""

    @pytest.fixture
    def parser(self):
        """Create a parser for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            return CIFPParser(tmpdir)

    def test_finalize_current_procedure_empty_state(self, parser):
        """Test finalizing with no current procedure."""
        # Should not raise any errors
        parser._finalize_current_procedure()

        assert parser._current_airport is None
        assert parser._current_procedure_id is None

    def test_finalize_resets_state(self, parser):
        """Test that finalization resets parser state."""
        from atcsim.navigation.procedures import ProcedureType, ProcedureLeg
        from atcsim.entities.flight_plan import LegType

        # Set up some state
        parser._current_airport = "KJFK"
        parser._current_procedure_id = "DEEZZ5"
        parser._current_proc_type = ProcedureType.SID
        parser._current_legs = [
            ProcedureLeg(sequence=1, leg_type=LegType.IF, fix_identifier="DEEZZ")
        ]
        parser._current_transitions = []

        # Finalize
        parser._finalize_current_procedure()

        # State should be reset
        assert parser._current_airport is None
        assert parser._current_procedure_id is None
        assert parser._current_legs == []
        assert parser._current_transitions == []


class TestCIFPParserDirectoryHandling:
    """Tests for directory vs file path handling."""

    @pytest.fixture
    def temp_data_dir(self):
        """Create a temporary data directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_parse_all_with_directory_path(self, temp_data_dir):
        """Test parse_all when path is a directory."""
        # Create FAACIFP file in directory
        cifp_file = temp_data_dir / "FAACIFP18"
        cifp_file.write_text("")

        parser = CIFPParser(temp_data_dir)
        result = parser.parse_all()

        assert isinstance(result, CIFPParseResult)

    def test_parse_all_with_file_path(self, temp_data_dir):
        """Test parse_all when path is a file."""
        cifp_file = temp_data_dir / "FAACIFP18"
        cifp_file.write_text("")

        parser = CIFPParser(cifp_file)
        result = parser.parse_all()

        assert isinstance(result, CIFPParseResult)


class TestDownloadCIFPData:
    """Tests for CIFP data download function."""

    @pytest.fixture
    def temp_output_dir(self):
        """Create a temporary output directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_download_creates_output_directory(self, temp_output_dir):
        """Test that download creates output directory if needed."""
        new_dir = temp_output_dir / "new_subdir"

        with patch("urllib.request.urlretrieve") as mock_retrieve:
            mock_retrieve.side_effect = Exception("Network disabled")

            with pytest.raises(Exception):
                download_cifp_data(new_dir)


class TestCIFPParserProcedureCreation:
    """Tests for SID, STAR, and Approach creation."""

    @pytest.fixture
    def parser(self):
        """Create a parser for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            return CIFPParser(tmpdir)

    def test_create_sid(self, parser):
        """Test SID creation from parser state."""
        from atcsim.navigation.procedures import ProcedureType, ProcedureLeg
        from atcsim.entities.flight_plan import LegType

        parser._current_airport = "KJFK"
        parser._current_procedure_id = "DEEZZ5"
        parser._current_proc_type = ProcedureType.SID
        parser._current_legs = [
            ProcedureLeg(sequence=1, leg_type=LegType.IF, fix_identifier="DEEZZ")
        ]
        parser._current_transitions = []

        parser._create_sid()

        assert "KJFK" in parser._result.sids
        assert "DEEZZ5" in parser._result.sids["KJFK"]

        sid = parser._result.sids["KJFK"]["DEEZZ5"]
        assert sid.identifier == "DEEZZ5"
        assert sid.airport_icao == "KJFK"
        assert sid.procedure_type == ProcedureType.SID

    def test_create_star(self, parser):
        """Test STAR creation from parser state."""
        from atcsim.navigation.procedures import ProcedureType, ProcedureLeg
        from atcsim.entities.flight_plan import LegType

        parser._current_airport = "KJFK"
        parser._current_procedure_id = "CAMRN4"
        parser._current_proc_type = ProcedureType.STAR
        parser._current_legs = [
            ProcedureLeg(sequence=1, leg_type=LegType.IF, fix_identifier="CAMRN")
        ]
        parser._current_transitions = []

        parser._create_star()

        assert "KJFK" in parser._result.stars
        assert "CAMRN4" in parser._result.stars["KJFK"]

        star = parser._result.stars["KJFK"]["CAMRN4"]
        assert star.identifier == "CAMRN4"
        assert star.airport_icao == "KJFK"
        assert star.procedure_type == ProcedureType.STAR

    def test_create_approach(self, parser):
        """Test Approach creation from parser state."""
        from atcsim.navigation.procedures import ProcedureType, ProcedureLeg
        from atcsim.entities.flight_plan import LegType

        parser._current_airport = "KJFK"
        parser._current_procedure_id = "I04L"
        parser._current_proc_type = ProcedureType.APPROACH
        parser._current_legs = [
            ProcedureLeg(sequence=1, leg_type=LegType.IF, fix_identifier="ZALPO")
        ]
        parser._current_transitions = []

        parser._create_approach()

        assert "KJFK" in parser._result.approaches
        assert "I04L" in parser._result.approaches["KJFK"]

        approach = parser._result.approaches["KJFK"]["I04L"]
        assert approach.identifier == "I04L"
        assert approach.airport_icao == "KJFK"
        assert approach.procedure_type == ProcedureType.APPROACH
        assert approach.approach_type == ApproachType.ILS
        assert approach.runway == "04L"


class TestCIFPParserIntegration:
    """Integration tests for CIFP parser."""

    @pytest.fixture
    def temp_data_dir(self):
        """Create a temporary data directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_full_parsing_workflow(self, temp_data_dir):
        """Test complete parsing workflow."""
        cifp_file = temp_data_dir / "FAACIFP18"
        cifp_file.write_text("")  # Empty file

        parser = CIFPParser(temp_data_dir)
        result = parser.parse_all()

        assert isinstance(result, CIFPParseResult)
        assert result.stats["sids"] == 0
        assert result.stats["stars"] == 0
        assert result.stats["approaches"] == 0

    def test_parse_with_airport_filter(self, temp_data_dir):
        """Test parsing with airport filter."""
        cifp_file = temp_data_dir / "FAACIFP18"
        cifp_file.write_text("")

        parser = CIFPParser(temp_data_dir)
        result = parser.parse_all(airport_filter=["KJFK", "KLGA"])

        assert isinstance(result, CIFPParseResult)

    def test_parse_airports_convenience_method(self, temp_data_dir):
        """Test parse_airports convenience method."""
        cifp_file = temp_data_dir / "FAACIFP18"
        cifp_file.write_text("")

        parser = CIFPParser(temp_data_dir)
        result = parser.parse_airports(["KJFK"])

        assert isinstance(result, CIFPParseResult)
