"""
CIFP (Coded Instrument Flight Procedures) parser.

Parses FAA CIFP data in ARINC 424 format including:
- SIDs (Standard Instrument Departures)
- STARs (Standard Terminal Arrival Routes)
- Instrument Approaches

ARINC 424 is a fixed-width data format standard for navigation databases.
https://www.faa.gov/air_traffic/flight_info/aeronav/digital_products/cifp/download/
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional, Iterator

from atcsim.entities.aircraft import Position3D
from atcsim.entities.flight_plan import (
    AltitudeConstraint,
    AltitudeConstraintType,
    SpeedConstraint,
    LegType,
)
from atcsim.navigation.procedures import (
    Procedure,
    ProcedureType,
    ProcedureLeg,
    ProcedureTransition,
    SID,
    STAR,
    Approach,
    ApproachType,
)


logger = logging.getLogger(__name__)


class ARINC424RecordType(Enum):
    """ARINC 424 record types."""

    AIRPORT = "PA"  # Airport reference point
    RUNWAY = "PG"  # Runway
    SID = "PD"  # SID
    STAR = "PE"  # STAR
    APPROACH = "PF"  # Approach
    WAYPOINT = "EA"  # Enroute waypoint
    NAVAID = "D"  # VHF Navaid (VOR/DME/TACAN)
    NDB = "DB"  # NDB navaid
    AIRWAY = "ER"  # Enroute airway


class ARINC424PathTerminator(Enum):
    """
    ARINC 424 path and terminator codes.

    These define how the aircraft navigates each leg.
    """

    IF = "IF"  # Initial Fix
    TF = "TF"  # Track to Fix
    CF = "CF"  # Course to Fix
    DF = "DF"  # Direct to Fix
    FA = "FA"  # Fix to Altitude
    FC = "FC"  # Track from Fix for Distance
    FD = "FD"  # Track from Fix to DME Distance
    FM = "FM"  # From Fix to Manual termination
    CA = "CA"  # Course to Altitude
    CD = "CD"  # Course to DME Distance
    CI = "CI"  # Course to Intercept
    CR = "CR"  # Course to Radial
    RF = "RF"  # Radius to Fix (arc)
    AF = "AF"  # Arc to Fix
    VA = "VA"  # Heading to Altitude
    VD = "VD"  # Heading to DME Distance
    VI = "VI"  # Heading to Intercept
    VM = "VM"  # Heading to Manual termination
    VR = "VR"  # Heading to Radial
    PI = "PI"  # Procedure Turn
    HA = "HA"  # Hold to Altitude
    HF = "HF"  # Hold to Fix
    HM = "HM"  # Hold to Manual


# Map ARINC 424 path terminators to our LegType
PATH_TERMINATOR_MAP = {
    "IF": LegType.IF,  # Initial Fix
    "TF": LegType.TF,  # Track to Fix
    "CF": LegType.CF,  # Course to Fix
    "DF": LegType.DF,  # Direct to Fix
    "FA": LegType.FA,  # Fix to Altitude
    "FC": LegType.FC,  # Fix to Course
    "FD": LegType.FD,  # Fix to DME
    "FM": LegType.FM,  # Fix to Manual
    "CA": LegType.CA,  # Course to Altitude
    "CD": LegType.CD,  # Course to DME
    "CI": LegType.CI,  # Course to Intercept
    "CR": LegType.CR,  # Course to Radial
    "RF": LegType.RF,  # Radius to Fix
    "AF": LegType.TF,  # Arc to Fix (use TF as fallback)
    "VA": LegType.VA,  # Heading to Altitude
    "VD": LegType.TF,  # Heading to DME (use TF as fallback)
    "VI": LegType.VI,  # Heading to Intercept
    "VM": LegType.VM,  # Heading to Manual
    "VR": LegType.TF,  # Heading to Radial (use TF as fallback)
    "PI": LegType.TF,  # Procedure Turn (use TF as fallback)
    "HA": LegType.HA,  # Hold to Altitude
    "HF": LegType.HF,  # Hold to Fix
    "HM": LegType.HM,  # Hold to Manual
}


@dataclass
class CIFPParseResult:
    """Results from parsing CIFP data."""

    sids: dict[str, dict[str, SID]] = field(default_factory=dict)  # airport -> {id -> SID}
    stars: dict[str, dict[str, STAR]] = field(default_factory=dict)  # airport -> {id -> STAR}
    approaches: dict[str, dict[str, Approach]] = field(default_factory=dict)  # airport -> {id -> Approach}

    errors: list[str] = field(default_factory=list)

    @property
    def stats(self) -> dict:
        return {
            "sids": sum(len(s) for s in self.sids.values()),
            "stars": sum(len(s) for s in self.stars.values()),
            "approaches": sum(len(a) for a in self.approaches.values()),
            "airports_with_procedures": len(
                set(self.sids.keys()) | set(self.stars.keys()) | set(self.approaches.keys())
            ),
            "errors": len(self.errors),
        }


class CIFPParser:
    """
    Parser for FAA CIFP data in ARINC 424 format.

    ARINC 424 uses fixed-width records (132 characters per line).
    Each record type has a specific column layout.

    Example:
        parser = CIFPParser("/path/to/FAACIFP18")
        result = parser.parse_all()

        # Or parse specific airports
        result = parser.parse_airports(["KJFK", "KLGA", "KEWR"])
    """

    # ARINC 424 record length
    RECORD_LENGTH = 132

    def __init__(self, data_path: str | Path):
        """
        Initialize CIFP parser.

        Args:
            data_path: Path to CIFP data file (FAACIFP18 or similar)
        """
        self.data_path = Path(data_path)
        self._result = CIFPParseResult()

        # Current parsing state
        self._current_airport: Optional[str] = None
        self._current_procedure_id: Optional[str] = None
        self._current_transition: Optional[str] = None
        self._current_legs: list[ProcedureLeg] = []
        self._current_transitions: list[ProcedureTransition] = []

    def parse_all(
        self,
        airport_filter: Optional[list[str]] = None
    ) -> CIFPParseResult:
        """
        Parse all CIFP procedure data.

        Args:
            airport_filter: Optional list of airport ICAO codes to parse

        Returns:
            CIFPParseResult with all parsed procedures
        """
        self._result = CIFPParseResult()

        if airport_filter:
            airport_filter = [a.upper() for a in airport_filter]

        cifp_file = self.data_path
        if cifp_file.is_dir():
            # Look for FAACIFP file
            for f in cifp_file.glob("FAACIFP*"):
                cifp_file = f
                break

        if not cifp_file.exists():
            logger.error(f"CIFP file not found at {cifp_file}")
            return self._result

        logger.info(f"Parsing CIFP data from {cifp_file}")

        try:
            for line in self._read_file(cifp_file):
                if len(line) < 13:
                    continue

                # Get record type and section
                record_type = line[4:6]

                # Check if this is a procedure record
                if record_type in ("PD", "PE", "PF"):
                    # Get airport
                    airport = line[6:10].strip()

                    # Filter by airport if specified
                    if airport_filter and airport not in airport_filter:
                        continue

                    if record_type == "PD":
                        self._parse_sid_record(line, airport)
                    elif record_type == "PE":
                        self._parse_star_record(line, airport)
                    elif record_type == "PF":
                        self._parse_approach_record(line, airport)

            # Finalize any pending procedure
            self._finalize_current_procedure()

        except Exception as e:
            self._result.errors.append(f"Error parsing CIFP: {e}")
            logger.error(f"Error parsing CIFP: {e}")

        logger.info(
            f"Parsed {self._result.stats['sids']} SIDs, "
            f"{self._result.stats['stars']} STARs, "
            f"{self._result.stats['approaches']} approaches"
        )

        return self._result

    def parse_airports(self, airports: list[str]) -> CIFPParseResult:
        """Parse procedures for specific airports."""
        return self.parse_all(airport_filter=airports)

    def _parse_sid_record(self, line: str, airport: str) -> None:
        """Parse a SID (PD) record."""
        self._parse_procedure_record(line, airport, ProcedureType.SID)

    def _parse_star_record(self, line: str, airport: str) -> None:
        """Parse a STAR (PE) record."""
        self._parse_procedure_record(line, airport, ProcedureType.STAR)

    def _parse_approach_record(self, line: str, airport: str) -> None:
        """Parse an Approach (PF) record."""
        self._parse_procedure_record(line, airport, ProcedureType.APPROACH)

    def _parse_procedure_record(
        self, line: str, airport: str, proc_type: ProcedureType
    ) -> None:
        """Parse a procedure record (SID, STAR, or Approach)."""
        try:
            # Extract procedure identifier
            procedure_id = line[13:19].strip()

            # Route type (for SIDs/STARs: transition type)
            route_type = line[19:20].strip()

            # Transition identifier
            transition_id = line[20:25].strip()

            # Sequence number
            seq_str = line[26:29].strip()
            sequence = int(seq_str) if seq_str else 0

            # Check if this is a new procedure
            if procedure_id != self._current_procedure_id or airport != self._current_airport:
                # Finalize previous procedure
                self._finalize_current_procedure()

                # Start new procedure
                self._current_airport = airport
                self._current_procedure_id = procedure_id
                self._current_transition = None
                self._current_legs = []
                self._current_transitions = []
                self._current_proc_type = proc_type

            # Check if this is a new transition
            if transition_id and transition_id != self._current_transition:
                # Save current transition if we have legs
                if self._current_legs and self._current_transition:
                    trans = ProcedureTransition(
                        name=self._current_transition,
                        transition_type=self._determine_transition_type(route_type),
                        legs=self._current_legs.copy(),
                    )
                    self._current_transitions.append(trans)
                    self._current_legs = []

                self._current_transition = transition_id

            # Parse leg
            leg = self._parse_leg(line)
            if leg:
                self._current_legs.append(leg)

        except Exception as e:
            self._result.errors.append(f"Error parsing procedure record: {e}")

    def _parse_leg(self, line: str) -> Optional[ProcedureLeg]:
        """Parse a procedure leg from an ARINC 424 record."""
        try:
            # Fix identifier
            fix_id = line[29:34].strip()

            # Path and terminator
            path_term = line[47:49].strip()
            leg_type = PATH_TERMINATOR_MAP.get(path_term, LegType.TF)

            # Turn direction (L/R)
            turn_dir = line[49:50].strip()
            turn_direction = turn_dir if turn_dir in ("L", "R") else None

            # Course/Track
            course_str = line[70:74].strip()
            course = float(course_str) / 10 if course_str else None

            # Distance
            dist_str = line[74:78].strip()
            distance = float(dist_str) / 10 if dist_str else None

            # Altitude constraints
            alt1_str = line[84:89].strip()
            alt2_str = line[89:94].strip()
            alt_desc = line[83:84].strip()

            altitude_constraint = self._parse_altitude_constraint(
                alt_desc, alt1_str, alt2_str
            )

            # Speed constraint
            speed_str = line[99:102].strip()
            speed_desc = line[118:119].strip()

            speed_constraint = None
            if speed_str:
                speed = int(speed_str)
                speed_constraint = SpeedConstraint(
                    speed=speed,
                    constraint_type=self._map_speed_constraint_type(speed_desc),
                )

            # Flyover flag (column 22)
            flyover = line[21:22].strip() == "Y"

            return ProcedureLeg(
                sequence=0,  # Will be set when finalizing
                leg_type=leg_type,
                fix_identifier=fix_id if fix_id else None,
                course=course,
                distance=distance,
                altitude_constraint=altitude_constraint,
                speed_constraint=speed_constraint,
                turn_direction=turn_direction,
                flyover=flyover,
            )

        except Exception as e:
            self._result.errors.append(f"Error parsing leg: {e}")
            return None

    def _parse_altitude_constraint(
        self,
        alt_desc: str,
        alt1_str: str,
        alt2_str: str,
    ) -> Optional[AltitudeConstraint]:
        """Parse altitude constraint from ARINC 424 format."""
        if not alt1_str:
            return None

        try:
            # Parse altitude values
            alt1 = self._parse_altitude_value(alt1_str)
            alt2 = self._parse_altitude_value(alt2_str) if alt2_str else None

            if alt1 is None:
                return None

            # Determine constraint type from descriptor
            # @ = at, + = at or above, - = at or below, B = between
            if alt_desc == "@":
                return AltitudeConstraint(
                    altitude1=int(alt1),
                    constraint_type=AltitudeConstraintType.AT,
                )
            elif alt_desc == "+":
                return AltitudeConstraint(
                    altitude1=int(alt1),
                    constraint_type=AltitudeConstraintType.AT_OR_ABOVE,
                )
            elif alt_desc == "-":
                return AltitudeConstraint(
                    altitude1=int(alt1),
                    constraint_type=AltitudeConstraintType.AT_OR_BELOW,
                )
            elif alt_desc == "B" and alt2 is not None:
                return AltitudeConstraint(
                    altitude1=int(alt1),  # Upper limit
                    altitude2=int(alt2),  # Lower limit
                    constraint_type=AltitudeConstraintType.BETWEEN,
                )
            else:
                # Default to AT
                return AltitudeConstraint(
                    altitude1=int(alt1),
                    constraint_type=AltitudeConstraintType.AT,
                )

        except Exception:
            return None

    def _parse_altitude_value(self, alt_str: str) -> Optional[float]:
        """Parse altitude value from ARINC 424 format."""
        if not alt_str:
            return None

        alt_str = alt_str.strip()

        # Check for flight level
        if alt_str.startswith("FL"):
            try:
                return float(alt_str[2:]) * 100
            except ValueError:
                return None

        # Check for direct value (in hundreds of feet)
        try:
            # ARINC 424 stores altitudes in different formats
            if len(alt_str) <= 3:
                # Hundreds of feet
                return float(alt_str) * 100
            else:
                # Direct feet value
                return float(alt_str)
        except ValueError:
            return None

    def _map_speed_constraint_type(self, desc: str) -> AltitudeConstraintType:
        """Map speed constraint descriptor to constraint type."""
        if desc == "+":
            return AltitudeConstraintType.AT_OR_ABOVE
        elif desc == "-":
            return AltitudeConstraintType.AT_OR_BELOW
        else:
            return AltitudeConstraintType.AT

    def _determine_transition_type(self, route_type: str) -> str:
        """Determine transition type from route type code."""
        # ARINC 424 route types
        type_map = {
            "1": "ENROUTE",  # Enroute transition
            "2": "COMMON",  # Common route
            "3": "RUNWAY",  # Runway transition
            "4": "COMMON",  # Common route
            "5": "APPROACH",  # Approach transition
            "6": "MISSED",  # Missed approach
            "7": "OPTIONAL",  # Optional transition
            "F": "FIX",  # Fix transition
            "A": "ALL",  # All runways
        }
        return type_map.get(route_type, "COMMON")

    def _finalize_current_procedure(self) -> None:
        """Finalize and store the current procedure being parsed."""
        if not self._current_procedure_id or not self._current_airport:
            return

        # Add any remaining legs as a transition
        if self._current_legs:
            if self._current_transition:
                trans = ProcedureTransition(
                    name=self._current_transition,
                    transition_type="COMMON",
                    legs=self._current_legs.copy(),
                )
                self._current_transitions.append(trans)
            else:
                # No transition, legs are the common route
                pass

        # Number the legs
        all_legs = []
        for trans in self._current_transitions:
            for i, leg in enumerate(trans.legs):
                leg.sequence = i + 1
            all_legs.extend(trans.legs)

        # Also number direct legs
        for i, leg in enumerate(self._current_legs):
            leg.sequence = i + 1

        proc_type = getattr(self, "_current_proc_type", ProcedureType.SID)

        if proc_type == ProcedureType.SID:
            self._create_sid()
        elif proc_type == ProcedureType.STAR:
            self._create_star()
        elif proc_type == ProcedureType.APPROACH:
            self._create_approach()

        # Reset state
        self._current_airport = None
        self._current_procedure_id = None
        self._current_transition = None
        self._current_legs = []
        self._current_transitions = []

    def _create_sid(self) -> None:
        """Create a SID from current parsing state."""
        airport = self._current_airport
        proc_id = self._current_procedure_id

        # Combine all legs
        all_legs = self._current_legs.copy()
        for trans in self._current_transitions:
            all_legs.extend(trans.legs)

        # Re-number
        for i, leg in enumerate(all_legs):
            leg.sequence = i + 1

        # Extract first runway from transitions
        runway = None
        for trans in self._current_transitions:
            if trans.transition_type == "RUNWAY":
                runway = trans.name
                break

        sid = SID(
            identifier=proc_id,
            name=proc_id,
            airport_icao=airport,
            common_route=all_legs,
            transitions=self._current_transitions.copy(),
            runway=runway,
        )

        if airport not in self._result.sids:
            self._result.sids[airport] = {}
        self._result.sids[airport][proc_id] = sid

    def _create_star(self) -> None:
        """Create a STAR from current parsing state."""
        airport = self._current_airport
        proc_id = self._current_procedure_id

        # Combine all legs
        all_legs = self._current_legs.copy()
        for trans in self._current_transitions:
            all_legs.extend(trans.legs)

        # Re-number
        for i, leg in enumerate(all_legs):
            leg.sequence = i + 1

        # Extract first runway from transitions
        runway = None
        for trans in self._current_transitions:
            if trans.transition_type == "RUNWAY":
                runway = trans.name
                break

        star = STAR(
            identifier=proc_id,
            name=proc_id,
            airport_icao=airport,
            common_route=all_legs,
            transitions=self._current_transitions.copy(),
            runway=runway,
        )

        if airport not in self._result.stars:
            self._result.stars[airport] = {}
        self._result.stars[airport][proc_id] = star

    def _create_approach(self) -> None:
        """Create an Approach from current parsing state."""
        airport = self._current_airport
        proc_id = self._current_procedure_id

        # Combine all legs
        all_legs = self._current_legs.copy()
        for trans in self._current_transitions:
            all_legs.extend(trans.legs)

        # Re-number
        for i, leg in enumerate(all_legs):
            leg.sequence = i + 1

        # Determine approach type from identifier
        approach_type = self._determine_approach_type(proc_id)

        # Extract runway from procedure id (e.g., "I04L" -> "04L")
        runway = self._extract_runway(proc_id)

        approach = Approach(
            identifier=proc_id,
            name=proc_id,
            airport_icao=airport,
            common_route=all_legs,
            transitions=self._current_transitions.copy(),
            approach_type=approach_type,
            runway=runway,
        )

        if airport not in self._result.approaches:
            self._result.approaches[airport] = {}
        self._result.approaches[airport][proc_id] = approach

    def _determine_approach_type(self, proc_id: str) -> ApproachType:
        """Determine approach type from procedure identifier."""
        proc_id = proc_id.upper()

        if proc_id.startswith("I"):
            return ApproachType.ILS
        elif proc_id.startswith("R"):
            return ApproachType.RNAV_GPS
        elif proc_id.startswith("V"):
            return ApproachType.VOR
        elif proc_id.startswith("N"):
            return ApproachType.NDB
        elif proc_id.startswith("L"):
            return ApproachType.LOC
        elif proc_id.startswith("B"):
            return ApproachType.LOC_BC
        elif proc_id.startswith("S"):
            return ApproachType.VOR_DME
        elif proc_id.startswith("D"):
            return ApproachType.VOR_DME
        elif proc_id.startswith("P"):
            return ApproachType.LDA
        elif proc_id.startswith("X"):
            return ApproachType.LDA
        elif proc_id.startswith("H"):
            return ApproachType.RNAV_RNP
        else:
            return ApproachType.RNAV_GPS  # Default

    def _extract_runway(self, proc_id: str) -> str:
        """Extract runway identifier from procedure ID."""
        # Approach IDs often include runway (e.g., "I04L", "R22R", "V13")
        match = re.search(r"(\d{2}[LRC]?)", proc_id)
        if match:
            return match.group(1)
        return ""

    def _read_file(self, filepath: Path) -> Iterator[str]:
        """Read file line by line."""
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                for line in f:
                    yield line.rstrip("\n\r")
        except UnicodeDecodeError:
            with open(filepath, "r", encoding="latin-1") as f:
                for line in f:
                    yield line.rstrip("\n\r")


def download_cifp_data(output_dir: str | Path) -> Path:
    """
    Download current CIFP data from FAA.

    Args:
        output_dir: Directory to save downloaded data

    Returns:
        Path to downloaded CIFP file
    """
    import urllib.request
    import zipfile

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # FAA CIFP download URL
    url = "https://aeronav.faa.gov/Upload_313-d/cifp/CIFP_241212.zip"

    zip_path = output_dir / "CIFP.zip"

    logger.info(f"Downloading CIFP data from {url}")

    try:
        urllib.request.urlretrieve(url, zip_path)

        # Extract
        with zipfile.ZipFile(zip_path, "r") as z:
            z.extractall(output_dir)

        # Find the extracted CIFP file
        for f in output_dir.glob("FAACIFP*"):
            logger.info(f"Extracted CIFP data to {f}")
            return f

        return output_dir

    except Exception as e:
        logger.error(f"Failed to download CIFP data: {e}")
        raise
