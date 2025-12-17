"""
NASR (National Airspace System Resources) data parser.

Parses FAA NASR 28-day subscription data including:
- Airports (APT.txt)
- Navaids (NAV.txt)
- Fixes (FIX.txt)
- Airways (AWY.txt)

NASR data format: Fixed-width text files with record type indicators.
https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Iterator

from atcsim.entities.aircraft import Position3D, AircraftCategory
from atcsim.entities.airport import (
    Airport,
    Runway,
    RunwayEnd,
    Gate,
    ILSData,
    RunwaySurface,
)
from atcsim.navigation.waypoint import (
    Fix,
    FixType,
    Navaid,
    NavaidType,
    NavaidClass,
    Airway,
    AirwayType,
    AirwaySegment,
)


logger = logging.getLogger(__name__)


@dataclass
class NASRParseResult:
    """Results from parsing NASR data."""

    airports: dict[str, Airport] = field(default_factory=dict)
    runways: dict[str, list[Runway]] = field(default_factory=dict)  # icao -> runways
    navaids: dict[str, Navaid] = field(default_factory=dict)
    fixes: dict[str, Fix] = field(default_factory=dict)
    airways: dict[str, Airway] = field(default_factory=dict)

    errors: list[str] = field(default_factory=list)

    @property
    def stats(self) -> dict:
        return {
            "airports": len(self.airports),
            "runways": sum(len(r) for r in self.runways.values()),
            "navaids": len(self.navaids),
            "fixes": len(self.fixes),
            "airways": len(self.airways),
            "errors": len(self.errors),
        }


class NASRParser:
    """
    Parser for FAA NASR subscription data.

    NASR data is distributed as fixed-width text files in ZIP archives.
    This parser handles the most common record types for simulation purposes.

    Example:
        parser = NASRParser("/path/to/nasr/data")
        result = parser.parse_all()

        # Or parse specific files
        airports = parser.parse_airports()
        navaids = parser.parse_navaids()
    """

    def __init__(self, data_path: str | Path):
        """
        Initialize NASR parser.

        Args:
            data_path: Path to directory containing NASR data files
        """
        self.data_path = Path(data_path)
        self._result = NASRParseResult()

    def parse_all(self, region_filter: Optional[str] = None) -> NASRParseResult:
        """
        Parse all NASR data files.

        Args:
            region_filter: Optional region code to filter (e.g., "AEA" for Eastern)

        Returns:
            NASRParseResult with all parsed data
        """
        self._result = NASRParseResult()

        # Parse in order of dependencies
        self.parse_airports(region_filter)
        self.parse_navaids(region_filter)
        self.parse_fixes(region_filter)
        self.parse_airways()

        return self._result

    def parse_airports(self, region_filter: Optional[str] = None) -> dict[str, Airport]:
        """
        Parse APT.txt for airport data.

        APT record format (selected fields):
        - Cols 1-3: Record type (APT = airport, RWY = runway, etc.)
        - Cols 4-14: Landing facility site number
        - Cols 15-17: Landing facility type (AIRPORT, HELIPORT, etc.)
        - Cols 28-31: ICAO identifier
        - Cols 133-142: Latitude (degrees-minutes-seconds)
        - Cols 143-154: Longitude (degrees-minutes-seconds)
        - Cols 155-161: Elevation (tenths of feet)
        """
        apt_file = self.data_path / "APT.txt"

        if not apt_file.exists():
            logger.warning(f"APT.txt not found at {apt_file}")
            return self._result.airports

        logger.info(f"Parsing airports from {apt_file}")

        current_airport_id = None
        runway_data: dict[str, list[dict]] = {}

        try:
            for line in self._read_file(apt_file):
                record_type = line[:3].strip()

                if record_type == "APT":
                    airport = self._parse_apt_record(line, region_filter)
                    if airport:
                        self._result.airports[airport.icao_code] = airport
                        current_airport_id = airport.icao_code
                        runway_data[current_airport_id] = []

                elif record_type == "RWY" and current_airport_id:
                    rwy = self._parse_rwy_record(line)
                    if rwy:
                        runway_data[current_airport_id].append(rwy)

        except Exception as e:
            self._result.errors.append(f"Error parsing APT.txt: {e}")
            logger.error(f"Error parsing airports: {e}")

        # Build runway objects and attach to airports
        for icao, rwy_list in runway_data.items():
            if icao in self._result.airports:
                runways = self._build_runways(rwy_list)
                self._result.runways[icao] = runways
                self._result.airports[icao].runways = runways

        logger.info(f"Parsed {len(self._result.airports)} airports")
        return self._result.airports

    def _parse_apt_record(
        self, line: str, region_filter: Optional[str]
    ) -> Optional[Airport]:
        """Parse a single APT record line."""
        try:
            # Check facility type - we only want airports
            facility_type = line[14:27].strip()
            if facility_type not in ("AIRPORT", ""):
                return None

            # Region filter
            if region_filter:
                region = line[88:91].strip()
                if region != region_filter:
                    return None

            # Get identifiers
            faa_id = line[27:31].strip()
            icao_id = line[1210:1217].strip() if len(line) > 1217 else ""

            # Use FAA ID with K prefix if no ICAO
            if not icao_id:
                if len(faa_id) == 3:
                    icao_id = f"K{faa_id}"
                else:
                    icao_id = faa_id

            if not icao_id:
                return None

            # Parse position
            lat = self._parse_dms(line[538:550].strip())
            lon = self._parse_dms(line[565:577].strip())

            if lat is None or lon is None:
                return None

            # Elevation
            elev_str = line[578:585].strip()
            elevation = float(elev_str) if elev_str else 0.0

            # Name
            name = line[133:183].strip()

            # Magnetic variation
            mag_var_str = line[586:589].strip()
            mag_var = float(mag_var_str) if mag_var_str else 0.0
            if line[589:590] == "W":
                mag_var = -mag_var

            return Airport(
                icao_code=icao_id.upper(),
                name=name,
                position=Position3D(lat, lon, elevation),
                elevation_ft=elevation,
                magnetic_variation=mag_var,
                runways=[],
                gates=[],
            )

        except Exception as e:
            self._result.errors.append(f"Error parsing APT record: {e}")
            return None

    def _parse_rwy_record(self, line: str) -> Optional[dict]:
        """Parse a runway record."""
        try:
            # Runway identification
            rwy_id = line[16:23].strip()
            if not rwy_id:
                return None

            # Dimensions
            length_str = line[23:28].strip()
            width_str = line[28:32].strip()

            length = int(length_str) if length_str else 0
            width = int(width_str) if width_str else 0

            # Surface
            surface_code = line[32:44].strip()

            # Base end data
            base_id = line[65:68].strip()
            base_heading_str = line[68:71].strip()
            base_lat = self._parse_dms(line[103:115].strip())
            base_lon = self._parse_dms(line[130:142].strip())
            base_elev_str = line[142:149].strip()
            base_elev = float(base_elev_str) if base_elev_str else 0.0

            # Reciprocal end data
            recip_id = line[287:290].strip()
            recip_heading_str = line[290:293].strip()
            recip_lat = self._parse_dms(line[325:337].strip())
            recip_lon = self._parse_dms(line[352:364].strip())
            recip_elev_str = line[364:371].strip()
            recip_elev = float(recip_elev_str) if recip_elev_str else 0.0

            return {
                "id": rwy_id,
                "length": length,
                "width": width,
                "surface": surface_code,
                "base_id": base_id,
                "base_heading": int(base_heading_str) if base_heading_str else 0,
                "base_lat": base_lat,
                "base_lon": base_lon,
                "base_elev": base_elev,
                "recip_id": recip_id,
                "recip_heading": int(recip_heading_str) if recip_heading_str else 0,
                "recip_lat": recip_lat,
                "recip_lon": recip_lon,
                "recip_elev": recip_elev,
            }

        except Exception as e:
            self._result.errors.append(f"Error parsing RWY record: {e}")
            return None

    def _build_runways(self, rwy_data: list[dict]) -> list[Runway]:
        """Build Runway objects from parsed data."""
        runways = []

        for rwy in rwy_data:
            if rwy["base_lat"] is None or rwy["base_lon"] is None:
                continue

            # Map surface code to enum
            surface = self._map_surface(rwy["surface"])

            # Build runway ends
            base_end = RunwayEnd(
                designator=rwy["base_id"],
                heading=float(rwy["base_heading"]),
                threshold_position=Position3D(
                    rwy["base_lat"],
                    rwy["base_lon"],
                    rwy["base_elev"]
                ),
                threshold_elevation=rwy["base_elev"],
                displaced_threshold=0.0,
            )

            recip_end = None
            if rwy["recip_lat"] is not None and rwy["recip_lon"] is not None:
                recip_end = RunwayEnd(
                    designator=rwy["recip_id"],
                    heading=float(rwy["recip_heading"]),
                    threshold_position=Position3D(
                        rwy["recip_lat"],
                        rwy["recip_lon"],
                        rwy["recip_elev"]
                    ),
                    threshold_elevation=rwy["recip_elev"],
                    displaced_threshold=0.0,
                )

            runway = Runway(
                identifier=rwy["id"],
                length=float(rwy["length"]),
                width=float(rwy["width"]),
                surface=surface,
                primary_end=base_end,
                secondary_end=recip_end,
            )
            runways.append(runway)

        return runways

    def _map_surface(self, code: str) -> RunwaySurface:
        """Map NASR surface code to RunwaySurface enum."""
        code = code.upper()

        surface_map = {
            "ASPH": RunwaySurface.ASPHALT,
            "CONC": RunwaySurface.CONCRETE,
            "ASPH-CONC": RunwaySurface.ASPHALT,
            "CONC-ASPH": RunwaySurface.CONCRETE,
            "TURF": RunwaySurface.GRASS,
            "GRASS": RunwaySurface.GRASS,
            "GRVL": RunwaySurface.GRAVEL,
            "GRAVEL": RunwaySurface.GRAVEL,
            "DIRT": RunwaySurface.DIRT,
            "WATER": RunwaySurface.WATER,
        }

        for key, surface in surface_map.items():
            if key in code:
                return surface

        return RunwaySurface.ASPHALT  # Default

    def parse_navaids(self, region_filter: Optional[str] = None) -> dict[str, Navaid]:
        """
        Parse NAV.txt for navaid data.

        NAV record format (selected fields):
        - Cols 1-4: Record type (NAV1, NAV2, etc.)
        - Cols 5-8: Facility type (VOR, VORTAC, NDB, etc.)
        - Cols 9-12: Facility identifier
        - Cols 43-72: Facility name
        - Cols 372-384: Latitude
        - Cols 397-409: Longitude
        """
        nav_file = self.data_path / "NAV.txt"

        if not nav_file.exists():
            logger.warning(f"NAV.txt not found at {nav_file}")
            return self._result.navaids

        logger.info(f"Parsing navaids from {nav_file}")

        try:
            for line in self._read_file(nav_file):
                record_type = line[:4].strip()

                if record_type == "NAV1":
                    navaid = self._parse_nav1_record(line, region_filter)
                    if navaid:
                        self._result.navaids[navaid.identifier] = navaid

        except Exception as e:
            self._result.errors.append(f"Error parsing NAV.txt: {e}")
            logger.error(f"Error parsing navaids: {e}")

        logger.info(f"Parsed {len(self._result.navaids)} navaids")
        return self._result.navaids

    def _parse_nav1_record(
        self, line: str, region_filter: Optional[str]
    ) -> Optional[Navaid]:
        """Parse a NAV1 record line."""
        try:
            # Facility type
            facility_type = line[8:28].strip()

            # Map to NavaidType
            navaid_type = self._map_navaid_type(facility_type)
            if navaid_type is None:
                return None

            # Identifier
            identifier = line[4:8].strip()
            if not identifier:
                return None

            # Name
            name = line[42:72].strip()

            # Position
            lat = self._parse_dms(line[371:385].strip())
            lon = self._parse_dms(line[396:411].strip())

            if lat is None or lon is None:
                return None

            # Elevation
            elev_str = line[411:417].strip()
            elevation = float(elev_str) if elev_str else 0.0

            # Frequency
            freq_str = line[533:539].strip()
            frequency = float(freq_str) / 100 if freq_str else None

            # Magnetic variation
            mag_var_str = line[479:483].strip()
            mag_var = float(mag_var_str) if mag_var_str else 0.0
            if len(line) > 483 and line[483:484] == "W":
                mag_var = -mag_var

            return Navaid(
                identifier=identifier.upper(),
                name=name,
                navaid_type=navaid_type,
                navaid_class=NavaidClass.HIGH,  # Default, could parse from data
                position=Position3D(lat, lon, elevation),
                frequency=frequency,
                magnetic_variation=mag_var,
            )

        except Exception as e:
            self._result.errors.append(f"Error parsing NAV1 record: {e}")
            return None

    def _map_navaid_type(self, code: str) -> Optional[NavaidType]:
        """Map NASR navaid type to NavaidType enum."""
        code = code.upper()

        if "VORTAC" in code:
            return NavaidType.VORTAC
        elif "VOR/DME" in code or "VOR-DME" in code:
            return NavaidType.VOR_DME
        elif "VOR" in code:
            return NavaidType.VOR
        elif "TACAN" in code:
            return NavaidType.TACAN
        elif "NDB/DME" in code:
            return NavaidType.NDB_DME
        elif "NDB" in code:
            return NavaidType.NDB
        elif "DME" in code:
            return NavaidType.DME

        return None

    def parse_fixes(self, region_filter: Optional[str] = None) -> dict[str, Fix]:
        """
        Parse FIX.txt for fix/waypoint data.

        FIX record format:
        - Cols 1-5: Fix identifier
        - Cols 6-35: Fix state/region
        - Cols 66-80: Latitude
        - Cols 81-95: Longitude
        """
        fix_file = self.data_path / "FIX.txt"

        if not fix_file.exists():
            logger.warning(f"FIX.txt not found at {fix_file}")
            return self._result.fixes

        logger.info(f"Parsing fixes from {fix_file}")

        try:
            for line in self._read_file(fix_file):
                fix = self._parse_fix_record(line, region_filter)
                if fix:
                    self._result.fixes[fix.identifier] = fix

        except Exception as e:
            self._result.errors.append(f"Error parsing FIX.txt: {e}")
            logger.error(f"Error parsing fixes: {e}")

        logger.info(f"Parsed {len(self._result.fixes)} fixes")
        return self._result.fixes

    def _parse_fix_record(
        self, line: str, region_filter: Optional[str]
    ) -> Optional[Fix]:
        """Parse a single FIX record."""
        try:
            # Identifier
            identifier = line[0:30].strip()
            if not identifier:
                return None

            # State/region
            state = line[30:50].strip()

            # Filter by state/region if specified
            if region_filter and region_filter not in state:
                return None

            # Position - FIX.txt uses decimal degrees
            lat_str = line[66:80].strip()
            lon_str = line[80:95].strip()

            # Try decimal format first
            try:
                lat = float(lat_str) if lat_str else None
                lon = float(lon_str) if lon_str else None
            except ValueError:
                # Fall back to DMS
                lat = self._parse_dms(lat_str)
                lon = self._parse_dms(lon_str)

            if lat is None or lon is None:
                return None

            # Determine fix type from usage
            fix_type = FixType.ENROUTE  # Default

            return Fix(
                identifier=identifier.upper(),
                name=identifier.upper(),
                fix_type=fix_type,
                position=Position3D(lat, lon, 0),
            )

        except Exception as e:
            self._result.errors.append(f"Error parsing FIX record: {e}")
            return None

    def parse_airways(self) -> dict[str, Airway]:
        """
        Parse AWY.txt for airway data.

        AWY record format:
        - AWY1: Airway identification
        - AWY2: Airway segment data
        """
        awy_file = self.data_path / "AWY.txt"

        if not awy_file.exists():
            logger.warning(f"AWY.txt not found at {awy_file}")
            return self._result.airways

        logger.info(f"Parsing airways from {awy_file}")

        current_airway_id = None
        airway_data: dict[str, dict] = {}

        try:
            for line in self._read_file(awy_file):
                record_type = line[:4].strip()

                if record_type == "AWY1":
                    current_airway_id = line[4:9].strip()
                    if current_airway_id and current_airway_id not in airway_data:
                        awy_type = self._determine_airway_type(current_airway_id)
                        airway_data[current_airway_id] = {
                            "type": awy_type,
                            "fixes": [],
                            "segments": [],
                        }

                elif record_type == "AWY2" and current_airway_id:
                    segment = self._parse_awy2_record(line)
                    if segment and current_airway_id in airway_data:
                        airway_data[current_airway_id]["segments"].append(segment)
                        # Track fixes
                        if segment["from_fix"] not in airway_data[current_airway_id]["fixes"]:
                            airway_data[current_airway_id]["fixes"].append(segment["from_fix"])
                        if segment["to_fix"] not in airway_data[current_airway_id]["fixes"]:
                            airway_data[current_airway_id]["fixes"].append(segment["to_fix"])

        except Exception as e:
            self._result.errors.append(f"Error parsing AWY.txt: {e}")
            logger.error(f"Error parsing airways: {e}")

        # Build Airway objects
        for awy_id, data in airway_data.items():
            segments = []
            for seg in data["segments"]:
                segments.append(AirwaySegment(
                    from_fix=seg["from_fix"],
                    to_fix=seg["to_fix"],
                    minimum_enroute_altitude=seg["mea"],
                    distance_nm=seg["distance"],
                    course_magnetic=seg["course"],
                ))

            airway = Airway(
                identifier=awy_id,
                airway_type=data["type"],
                base_altitude=18000 if data["type"] == AirwayType.JET else 1200,
                top_altitude=45000 if data["type"] == AirwayType.JET else 17999,
                fixes=data["fixes"],
                segments=segments,
            )
            self._result.airways[awy_id] = airway

        logger.info(f"Parsed {len(self._result.airways)} airways")
        return self._result.airways

    def _parse_awy2_record(self, line: str) -> Optional[dict]:
        """Parse an AWY2 segment record."""
        try:
            from_fix = line[15:45].strip()
            to_fix = line[116:146].strip()

            if not from_fix or not to_fix:
                return None

            # MEA (Minimum Enroute Altitude)
            mea_str = line[74:79].strip()
            mea = int(mea_str) * 100 if mea_str else 0

            # Distance
            dist_str = line[108:113].strip()
            distance = float(dist_str) if dist_str else 0.0

            # Course
            course_str = line[113:116].strip()
            course = float(course_str) if course_str else 0.0

            return {
                "from_fix": from_fix,
                "to_fix": to_fix,
                "mea": mea,
                "distance": distance,
                "course": course,
            }

        except Exception as e:
            self._result.errors.append(f"Error parsing AWY2 record: {e}")
            return None

    def _determine_airway_type(self, identifier: str) -> AirwayType:
        """Determine airway type from identifier."""
        if identifier.startswith("J"):
            return AirwayType.JET
        elif identifier.startswith("V"):
            return AirwayType.VICTOR
        elif identifier.startswith("T"):
            return AirwayType.RNAV_T
        elif identifier.startswith("Q"):
            return AirwayType.RNAV_Q
        else:
            return AirwayType.OTHER

    def _parse_dms(self, dms_str: str) -> Optional[float]:
        """
        Parse degrees-minutes-seconds string to decimal degrees.

        Handles formats:
        - "40-38-23.000N" (degrees-minutes-seconds with hemisphere)
        - "073-46-44.000W"
        - Seconds may have decimal portion
        """
        if not dms_str:
            return None

        try:
            # Handle different formats
            dms_str = dms_str.strip()

            # Check for hemisphere indicator
            hemisphere = 1
            if dms_str.endswith(("N", "E")):
                hemisphere = 1
                dms_str = dms_str[:-1]
            elif dms_str.endswith(("S", "W")):
                hemisphere = -1
                dms_str = dms_str[:-1]

            # Parse DMS
            parts = re.split(r"[-\s]+", dms_str)

            if len(parts) >= 3:
                degrees = float(parts[0])
                minutes = float(parts[1])
                seconds = float(parts[2]) if parts[2] else 0.0

                decimal = degrees + minutes / 60 + seconds / 3600
                return decimal * hemisphere
            elif len(parts) == 1:
                # Already decimal
                return float(parts[0]) * hemisphere

            return None

        except (ValueError, IndexError):
            return None

    def _read_file(self, filepath: Path) -> Iterator[str]:
        """Read file line by line, handling encoding issues."""
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                for line in f:
                    yield line
        except UnicodeDecodeError:
            # Try latin-1 as fallback
            with open(filepath, "r", encoding="latin-1") as f:
                for line in f:
                    yield line


def download_nasr_data(output_dir: str | Path, cycle: Optional[str] = None) -> Path:
    """
    Download current NASR subscription data from FAA.

    Args:
        output_dir: Directory to save downloaded data
        cycle: Optional specific cycle date (YYYY-MM-DD), defaults to current

    Returns:
        Path to extracted data directory
    """
    import urllib.request
    import zipfile
    from datetime import datetime

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # FAA NASR subscription URL
    base_url = "https://nfdc.faa.gov/webContent/28DaySub/"

    if cycle:
        # Use specific cycle
        filename = f"{cycle}_APT.zip"
    else:
        # Get current cycle
        # NASR cycles are on 28-day intervals starting from a known date
        filename = "current_APT.zip"  # Simplified - actual URL varies

    url = f"{base_url}{filename}"
    zip_path = output_dir / filename

    logger.info(f"Downloading NASR data from {url}")

    try:
        urllib.request.urlretrieve(url, zip_path)

        # Extract
        extract_dir = output_dir / "nasr"
        with zipfile.ZipFile(zip_path, "r") as z:
            z.extractall(extract_dir)

        logger.info(f"Extracted NASR data to {extract_dir}")
        return extract_dir

    except Exception as e:
        logger.error(f"Failed to download NASR data: {e}")
        raise
