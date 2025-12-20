"""
NOTAM (Notice to Air Missions) data model and parser.

Handles parsing and management of NOTAMs from various sources.

WARNING: SIMULATED NOTAMS - NOT FOR OPERATIONAL USE
======================================================
The NOTAMs provided by this module are MOCK/SIMULATED data for
training and simulation purposes only. They do NOT reflect actual
current NOTAMs from the FAA.

DO NOT use these NOTAMs for real flight planning or operations.

For real NOTAMs, consult:
- FAA NOTAM Search: https://notams.aim.faa.gov/notamSearch/
- FAA SWIM/FNS: https://scds.faa.gov (requires subscription)
- 1800wxbrief.com
- Your certified flight planning service

FAA API integration is pending. See:
- FAA API Portal: https://api.faa.gov
- NASA NOTAM API: https://dip.amesaero.nasa.gov
======================================================
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum, auto
from typing import Optional
from urllib.parse import urlencode

import aiohttp


logger = logging.getLogger(__name__)


# IMPORTANT: Current implementation uses MOCK NOTAMs for simulation.
# Real FAA NOTAM API integration pending (requires authentication).
# See module docstring for official NOTAM sources.
NOTAMS_ARE_SIMULATED = True

# FAA NOTAM API (requires authentication for full access)
FAA_NOTAM_API = "https://notams.faa.gov/dinsQueryWeb/queryRetrievalMapAction.do"


class NOTAMType(Enum):
    """Type of NOTAM."""

    # Standard NOTAM classifications
    NEW = "N"  # New NOTAM
    REPLACE = "R"  # Replaces previous NOTAM
    CANCEL = "C"  # Cancels previous NOTAM

    # By content
    DOMESTIC = "D"  # Domestic NOTAM
    FDC = "FDC"  # Flight Data Center (procedures, charts)
    POINTER = "P"  # Points to another facility's NOTAM
    MILITARY = "M"  # Military NOTAM
    SPECIAL = "S"  # Special activity airspace
    GPS = "GPS"  # GPS outages/interference


class NOTAMCategory(Enum):
    """NOTAM category/subject."""

    # Facility
    AERODROME = auto()  # Airport conditions
    RUNWAY = auto()  # Runway status
    TAXIWAY = auto()  # Taxiway status
    APRON = auto()  # Ramp/apron
    LIGHTING = auto()  # Airport lighting
    NAV = auto()  # Navigation aids
    COMM = auto()  # Communications

    # Airspace
    AIRSPACE = auto()  # Airspace restrictions
    OBSTACLE = auto()  # New obstacles
    MILITARY_OPS = auto()  # Military operations
    TFR = auto()  # Temporary Flight Restriction

    # Services
    SERVICES = auto()  # Airport services
    FUEL = auto()  # Fuel availability
    CUSTOMS = auto()  # Customs/immigration

    # Procedures
    SID = auto()  # Standard Instrument Departure
    STAR = auto()  # Standard Terminal Arrival
    IAP = auto()  # Instrument Approach Procedure
    ODP = auto()  # Obstacle Departure Procedure
    CHART = auto()  # Chart amendment

    # Other
    OTHER = auto()  # Miscellaneous


class NOTAMScope(Enum):
    """NOTAM scope/applicability."""

    AIRPORT = "A"  # Airport NOTAM
    ENROUTE = "E"  # Enroute NOTAM
    NAV_WARNING = "W"  # Navigation warning
    CLASS_1 = "K"  # Class I (distant dissemination)
    CLASS_2 = "L"  # Class II (local dissemination)


class NOTAMPurpose(Enum):
    """NOTAM purpose/traffic type affected."""

    IFR = "I"  # IFR flights
    VFR = "V"  # VFR flights
    IFR_VFR = "B"  # Both IFR and VFR
    CHECKLIST = "K"  # NOTAM checklist
    MISC = "M"  # Miscellaneous


class RunwayCondition(Enum):
    """Runway surface condition codes."""

    DRY = 1
    DAMP = 2
    WET = 3
    FROST = 4
    SLUSH = 5  # Dry snow
    WET_SNOW = 6
    ICE = 7
    COMPACTED_SNOW = 8
    FROZEN_RUTS = 9


@dataclass
class NOTAMLocation:
    """Geographic location for a NOTAM."""

    # Airport/facility
    facility_id: str = ""  # ICAO code

    # Geographic coordinates
    latitude: Optional[float] = None
    longitude: Optional[float] = None

    # Radius (for area NOTAMs)
    radius_nm: Optional[float] = None

    # Vertical extent
    lower_altitude_ft: Optional[int] = None
    upper_altitude_ft: Optional[int] = None


@dataclass
class RunwayStatus:
    """Status of a runway from NOTAM."""

    runway_id: str = ""  # e.g., "04L/22R"
    is_closed: bool = False
    condition: Optional[RunwayCondition] = None
    contamination_coverage: Optional[int] = None  # Percentage
    contamination_depth_inches: Optional[float] = None
    braking_action: Optional[str] = None  # GOOD, FAIR, POOR, NIL
    remarks: str = ""


@dataclass
class NOTAM:
    """
    Notice to Air Missions (NOTAM).

    Contains operational notices affecting flight safety.
    """

    # Identification
    notam_id: str = ""  # e.g., "A0001/24"
    notam_type: NOTAMType = NOTAMType.NEW
    category: NOTAMCategory = NOTAMCategory.OTHER

    # Location
    location: NOTAMLocation = field(default_factory=NOTAMLocation)
    fir: str = ""  # Flight Information Region

    # Scope and purpose
    scope: NOTAMScope = NOTAMScope.AIRPORT
    purpose: NOTAMPurpose = NOTAMPurpose.IFR_VFR
    traffic_affected: str = ""  # IFR, VFR, both

    # Validity
    effective_start: Optional[datetime] = None
    effective_end: Optional[datetime] = None
    is_permanent: bool = False

    # Schedule (for recurring NOTAMs)
    schedule: str = ""  # e.g., "MON-FRI 0800-1700"

    # Content
    text: str = ""  # Full NOTAM text
    decoded_text: str = ""  # Human-readable interpretation
    subject: str = ""  # Brief subject

    # For runway NOTAMs
    runway_status: Optional[RunwayStatus] = None

    # TFR information
    is_tfr: bool = False
    tfr_type: str = ""  # e.g., "VIP", "HAZARD", "SECURITY"

    # Accountability
    issuing_facility: str = ""
    issued_at: Optional[datetime] = None

    # Raw NOTAM
    raw_text: str = ""

    # Cache timestamp
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def is_active(self) -> bool:
        """Check if NOTAM is currently active."""
        now = datetime.now(timezone.utc)

        if self.effective_start and now < self.effective_start:
            return False

        if self.effective_end and now > self.effective_end:
            return False

        return True

    @property
    def is_runway_closure(self) -> bool:
        """Check if this NOTAM closes a runway."""
        if self.runway_status:
            return self.runway_status.is_closed
        return "RWY" in self.text.upper() and "CLSD" in self.text.upper()

    @property
    def is_airport_closure(self) -> bool:
        """Check if this NOTAM closes an airport."""
        text_upper = self.text.upper()
        return "AD CLSD" in text_upper or "AIRPORT CLOSED" in text_upper

    def affects_ifr(self) -> bool:
        """Check if NOTAM affects IFR operations."""
        return self.purpose in (NOTAMPurpose.IFR, NOTAMPurpose.IFR_VFR)

    def affects_vfr(self) -> bool:
        """Check if NOTAM affects VFR operations."""
        return self.purpose in (NOTAMPurpose.VFR, NOTAMPurpose.IFR_VFR)


class NOTAMParser:
    """Parser for NOTAM strings."""

    # ICAO NOTAM format patterns
    NOTAM_ID_PATTERN = re.compile(r"([A-Z]\d{4}/\d{2})")

    # Time pattern (YYMMDDHHMM)
    TIME_PATTERN = re.compile(r"(\d{10})")

    # Location pattern
    LOCATION_PATTERN = re.compile(r"([A-Z]{4})")

    # Q-line pattern (international format)
    Q_LINE_PATTERN = re.compile(
        r"Q\)([A-Z]{4})/([A-Z])/([A-Z])/([A-Z]{1,2})/([A-Z]{1,3})/"
        r"(\d{3})/(\d{3})/(\d{4}[NS])(\d{5}[EW])(\d{3})"
    )

    @classmethod
    def parse(cls, raw_text: str) -> NOTAM:
        """Parse a raw NOTAM string into a NOTAM object."""
        notam = NOTAM(raw_text=raw_text)
        notam.text = raw_text

        # Extract NOTAM ID
        id_match = cls.NOTAM_ID_PATTERN.search(raw_text)
        if id_match:
            notam.notam_id = id_match.group(1)

        # Determine type from prefix
        if raw_text.startswith("NOTAMN"):
            notam.notam_type = NOTAMType.NEW
        elif raw_text.startswith("NOTAMR"):
            notam.notam_type = NOTAMType.REPLACE
        elif raw_text.startswith("NOTAMC"):
            notam.notam_type = NOTAMType.CANCEL

        # Parse Q-line if present
        q_match = cls.Q_LINE_PATTERN.search(raw_text)
        if q_match:
            notam.fir = q_match.group(1)
            # Note: Q-line groups 2-5 (notam_code, scope, purpose, traffic)
            # are parsed but not currently used. Available for future expansion.

            # Parse altitude limits
            try:
                lower = int(q_match.group(6)) * 100
                upper = int(q_match.group(7)) * 100
                notam.location.lower_altitude_ft = lower
                notam.location.upper_altitude_ft = upper
            except ValueError:
                pass

            # Parse coordinates
            try:
                lat_str = q_match.group(8)
                lon_str = q_match.group(9)
                radius = int(q_match.group(10))

                lat_deg = int(lat_str[:2])
                lat_min = int(lat_str[2:4])
                lat = lat_deg + lat_min / 60
                if lat_str[-1] == "S":
                    lat = -lat

                lon_deg = int(lon_str[:3])
                lon_min = int(lon_str[3:5])
                lon = lon_deg + lon_min / 60
                if lon_str[-1] == "W":
                    lon = -lon

                notam.location.latitude = lat
                notam.location.longitude = lon
                notam.location.radius_nm = radius
            except (ValueError, IndexError):
                pass

        # Look for location identifier
        loc_match = cls.LOCATION_PATTERN.search(raw_text[:10])
        if loc_match:
            notam.location.facility_id = loc_match.group(1)

        # Categorize by content
        notam.category = cls._categorize(raw_text)

        # Check for TFR
        if "TFR" in raw_text.upper() or "TEMPORARY FLIGHT RESTRICTION" in raw_text.upper():
            notam.is_tfr = True
            notam.category = NOTAMCategory.TFR

        # Parse runway information
        notam.runway_status = cls._parse_runway_status(raw_text)

        # Create decoded text
        notam.decoded_text = cls._decode(raw_text)

        return notam

    @classmethod
    def _categorize(cls, text: str) -> NOTAMCategory:
        """Determine NOTAM category from content."""
        text_upper = text.upper()

        if "RWY" in text_upper or "RUNWAY" in text_upper:
            return NOTAMCategory.RUNWAY
        elif "TWY" in text_upper or "TAXIWAY" in text_upper:
            return NOTAMCategory.TAXIWAY
        elif "APRON" in text_upper or "RAMP" in text_upper:
            return NOTAMCategory.APRON
        elif any(x in text_upper for x in ["PAPI", "VASI", "ALS", "RCL", "TDZ", "LGT"]):
            return NOTAMCategory.LIGHTING
        elif any(x in text_upper for x in ["VOR", "DME", "NDB", "ILS", "LOC", "GS"]):
            return NOTAMCategory.NAV
        elif any(x in text_upper for x in ["TWR", "APP", "DEP", "CTR", "FSS", "FREQ"]):
            return NOTAMCategory.COMM
        elif any(x in text_upper for x in ["SID", "DP", "DEPARTURE"]):
            return NOTAMCategory.SID
        elif any(x in text_upper for x in ["STAR", "ARRIVAL"]):
            return NOTAMCategory.STAR
        elif any(x in text_upper for x in ["IAP", "APPROACH", "ILS", "RNAV", "RNP"]):
            return NOTAMCategory.IAP
        elif "TFR" in text_upper or "AIRSPACE" in text_upper:
            return NOTAMCategory.AIRSPACE
        elif any(x in text_upper for x in ["OBST", "CRANE", "TOWER"]):
            return NOTAMCategory.OBSTACLE
        elif "FUEL" in text_upper:
            return NOTAMCategory.FUEL
        elif "AD" in text_upper or "AERODROME" in text_upper:
            return NOTAMCategory.AERODROME
        else:
            return NOTAMCategory.OTHER

    @classmethod
    def _parse_runway_status(cls, text: str) -> Optional[RunwayStatus]:
        """Parse runway status from NOTAM text."""
        text_upper = text.upper()

        if "RWY" not in text_upper and "RUNWAY" not in text_upper:
            return None

        status = RunwayStatus()

        # Extract runway ID (e.g., "04L", "22R", "04L/22R")
        rwy_match = re.search(r"RWY?\s*(\d{2}[LRC]?(/\d{2}[LRC]?)?)", text_upper)
        if rwy_match:
            status.runway_id = rwy_match.group(1)

        # Check if closed
        status.is_closed = "CLSD" in text_upper or "CLOSED" in text_upper

        # Check braking action
        if "BRAKING ACTION" in text_upper:
            if "GOOD" in text_upper:
                status.braking_action = "GOOD"
            elif "FAIR" in text_upper:
                status.braking_action = "FAIR"
            elif "POOR" in text_upper:
                status.braking_action = "POOR"
            elif "NIL" in text_upper:
                status.braking_action = "NIL"

        return status

    @classmethod
    def _decode(cls, text: str) -> str:
        """Create human-readable interpretation of NOTAM."""
        # Common NOTAM abbreviations
        abbreviations = {
            "AD": "aerodrome",
            "RWY": "runway",
            "TWY": "taxiway",
            "CLSD": "closed",
            "U/S": "unserviceable",
            "OPR": "operating",
            "SVC": "service",
            "AVBL": "available",
            "AUTH": "authorized",
            "BTN": "between",
            "PERM": "permanent",
            "WEF": "with effect from",
            "TIL": "until",
            "UFN": "until further notice",
            "H24": "24 hours",
            "HJ": "sunrise to sunset",
            "HN": "sunset to sunrise",
            "EXC": "except",
            "FLT": "flight",
            "ACFT": "aircraft",
            "AP": "airport",
            "ARR": "arrival",
            "DEP": "departure",
            "LDG": "landing",
            "TKOF": "takeoff",
        }

        decoded = text
        for abbr, full in abbreviations.items():
            decoded = re.sub(rf"\b{abbr}\b", full, decoded, flags=re.IGNORECASE)

        return decoded


@dataclass
class NOTAMCache:
    """Cache for NOTAM data."""

    # By facility
    notams: dict[str, list[NOTAM]] = field(default_factory=dict)
    ttl_sec: int = 1800  # 30 minutes

    def get_notams(self, facility_id: str) -> list[NOTAM]:
        """Get cached NOTAMs for a facility."""
        facility_id = facility_id.upper()
        notams = self.notams.get(facility_id, [])

        if notams:
            # Check TTL
            now = datetime.now(timezone.utc)
            age = (now - notams[0].fetched_at).total_seconds()
            if age > self.ttl_sec:
                return []

        return [n for n in notams if n.is_active]

    def set_notams(self, facility_id: str, notams: list[NOTAM]) -> None:
        """Cache NOTAMs for a facility."""
        facility_id = facility_id.upper()
        now = datetime.now(timezone.utc)
        for notam in notams:
            notam.fetched_at = now
        self.notams[facility_id] = notams

    def clear(self) -> None:
        """Clear all cached NOTAMs."""
        self.notams.clear()


class NOTAMService:
    """
    NOTAM service for the simulator.

    Fetches and manages NOTAMs for airports and routes.
    """

    def __init__(
        self,
        cache: Optional[NOTAMCache] = None,
        timeout_sec: float = 30.0,
    ):
        """
        Initialize NOTAM service.

        Args:
            cache: NOTAM cache instance
            timeout_sec: Request timeout
        """
        self.cache = cache or NOTAMCache()
        self.timeout = aiohttp.ClientTimeout(total=timeout_sec)
        self._session: Optional[aiohttp.ClientSession] = None

        # Monitored facilities
        self.facilities: list[str] = []

        # Polling
        self._polling = False
        self._poll_task: Optional[asyncio.Task] = None
        self.poll_interval_sec = 1800  # 30 minutes

    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create HTTP session."""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=self.timeout)
        return self._session

    async def close(self) -> None:
        """Close the HTTP session."""
        if self._session and not self._session.closed:
            await self._session.close()

    def add_facility(self, facility_id: str) -> None:
        """Add a facility to monitor."""
        facility_id = facility_id.upper()
        if facility_id not in self.facilities:
            self.facilities.append(facility_id)

    def remove_facility(self, facility_id: str) -> None:
        """Remove a facility from monitoring."""
        facility_id = facility_id.upper()
        if facility_id in self.facilities:
            self.facilities.remove(facility_id)

    async def get_notams(
        self,
        facility_id: str,
        use_cache: bool = True,
    ) -> list[NOTAM]:
        """
        Get NOTAMs for a facility.

        Args:
            facility_id: ICAO code (e.g., "KJFK")
            use_cache: Whether to use cached data

        Returns:
            List of active NOTAMs
        """
        facility_id = facility_id.upper()

        # Check cache
        if use_cache:
            cached = self.cache.get_notams(facility_id)
            if cached:
                logger.debug(f"NOTAM cache hit for {facility_id}")
                return cached

        # For simulation, we'll create sample NOTAMs
        # In production, this would fetch from FAA NOTAM API
        notams = await self._fetch_notams(facility_id)

        self.cache.set_notams(facility_id, notams)
        return notams

    async def _fetch_notams(self, facility_id: str) -> list[NOTAM]:
        """
        Fetch NOTAMs from API.

        Note: FAA NOTAM API requires authentication. For simulation,
        we return representative sample NOTAMs based on facility.
        """
        facility_id = facility_id.upper()
        now = datetime.now(timezone.utc)

        # Facility-specific NOTAMs for realistic simulation
        facility_notams = self._get_facility_notams(facility_id, now)
        if facility_notams:
            return facility_notams

        # Generic NOTAMs for unlisted facilities
        return [
            NOTAM(
                notam_id=f"A0001/24",
                notam_type=NOTAMType.NEW,
                category=NOTAMCategory.LIGHTING,
                location=NOTAMLocation(facility_id=facility_id),
                text=f"!{facility_id} {facility_id} RWY ALS U/S",
                decoded_text=f"{facility_id} runway approach lighting system unserviceable",
                effective_start=now - timedelta(hours=2),
                effective_end=now + timedelta(hours=24),
            ),
        ]

    def _get_facility_notams(
        self, facility_id: str, now: datetime
    ) -> list[NOTAM]:
        """Get facility-specific NOTAMs for simulation."""
        notams_db: dict[str, list[NOTAM]] = {
            # ===== N90 (NYC TRACON) =====
            "KJFK": [
                NOTAM(
                    notam_id="A0123/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.RUNWAY,
                    location=NOTAMLocation(facility_id="KJFK"),
                    text="!JFK 01/123 JFK RWY 04R/22L CLSD 0600-1400 DAILY FOR MAINT",
                    decoded_text="JFK runway 04R/22L closed 0600-1400 daily for maintenance",
                    effective_start=now - timedelta(hours=6),
                    effective_end=now + timedelta(days=14),
                    schedule="0600-1400 DAILY",
                    runway_status=RunwayStatus(runway_id="04R/22L", is_closed=True),
                ),
                NOTAM(
                    notam_id="A0124/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.TAXIWAY,
                    location=NOTAMLocation(facility_id="KJFK"),
                    text="!JFK 01/124 JFK TWY K BTN TWY J AND TWY L CLSD",
                    decoded_text="JFK taxiway K between taxiway J and taxiway L closed",
                    effective_start=now - timedelta(hours=12),
                    effective_end=now + timedelta(days=7),
                ),
                NOTAM(
                    notam_id="A0125/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.NAV,
                    location=NOTAMLocation(facility_id="KJFK"),
                    text="!JFK 01/125 JFK ILS RWY 13L GP U/S",
                    decoded_text="JFK ILS runway 13L glidepath unserviceable",
                    effective_start=now - timedelta(hours=4),
                    effective_end=now + timedelta(hours=48),
                ),
                NOTAM(
                    notam_id="A0126/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.OBSTACLE,
                    location=NOTAMLocation(
                        facility_id="KJFK",
                        latitude=40.6450,
                        longitude=-73.7800,
                    ),
                    text="!JFK 01/126 JFK OBST CRANE 150FT AGL 1.2NM NE OF RWY 31L THR",
                    decoded_text="JFK obstacle crane 150ft AGL 1.2nm northeast of runway 31L threshold",
                    effective_start=now - timedelta(days=2),
                    effective_end=now + timedelta(days=30),
                ),
            ],
            "KLGA": [
                NOTAM(
                    notam_id="A0201/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.RUNWAY,
                    location=NOTAMLocation(facility_id="KLGA"),
                    text="!LGA 01/201 LGA RWY 04/22 EMAS NOT AVBL",
                    decoded_text="LGA runway 04/22 EMAS not available",
                    effective_start=now - timedelta(hours=24),
                    effective_end=now + timedelta(days=60),
                ),
                NOTAM(
                    notam_id="A0202/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.LIGHTING,
                    location=NOTAMLocation(facility_id="KLGA"),
                    text="!LGA 01/202 LGA RWY 31 PAPI OTS",
                    decoded_text="LGA runway 31 PAPI out of service",
                    effective_start=now - timedelta(hours=8),
                    effective_end=now + timedelta(hours=72),
                ),
                NOTAM(
                    notam_id="A0203/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.AERODROME,
                    location=NOTAMLocation(facility_id="KLGA"),
                    text="!LGA 01/203 LGA APRON TERMINAL B GATES 40-45 CLSD",
                    decoded_text="LGA apron Terminal B gates 40-45 closed",
                    effective_start=now - timedelta(days=1),
                    effective_end=now + timedelta(days=21),
                ),
            ],
            "KEWR": [
                NOTAM(
                    notam_id="A0301/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.RUNWAY,
                    location=NOTAMLocation(facility_id="KEWR"),
                    text="!EWR 01/301 EWR RWY 04R/22L REDUCED TO 9000FT AVBL FOR CONST",
                    decoded_text="EWR runway 04R/22L reduced to 9000ft available for construction",
                    effective_start=now - timedelta(days=3),
                    effective_end=now + timedelta(days=45),
                    runway_status=RunwayStatus(runway_id="04R/22L", is_closed=False),
                ),
                NOTAM(
                    notam_id="A0302/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.NAV,
                    location=NOTAMLocation(facility_id="KEWR"),
                    text="!EWR 01/302 EWR ILS RWY 04L CAT II/III NA",
                    decoded_text="EWR ILS runway 04L CAT II/III not authorized",
                    effective_start=now - timedelta(hours=48),
                    effective_end=now + timedelta(days=14),
                ),
                NOTAM(
                    notam_id="A0303/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.TAXIWAY,
                    location=NOTAMLocation(facility_id="KEWR"),
                    text="!EWR 01/303 EWR TWY Z BTN TWY A AND TERMINAL A CLSD",
                    decoded_text="EWR taxiway Z between taxiway A and Terminal A closed",
                    effective_start=now - timedelta(hours=6),
                    effective_end=now + timedelta(days=10),
                ),
            ],
            "KTEB": [
                NOTAM(
                    notam_id="A0401/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.RUNWAY,
                    location=NOTAMLocation(facility_id="KTEB"),
                    text="!TEB 01/401 TEB RWY 01/19 CLSD 2200-0600 DAILY NOISE ABATEMENT",
                    decoded_text="TEB runway 01/19 closed 2200-0600 daily noise abatement",
                    effective_start=now - timedelta(days=30),
                    effective_end=now + timedelta(days=365),
                    schedule="2200-0600 DAILY",
                ),
                NOTAM(
                    notam_id="A0402/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.SERVICES,
                    location=NOTAMLocation(facility_id="KTEB"),
                    text="!TEB 01/402 TEB CUSTOMS SVC AVBL BY PPR ONLY",
                    decoded_text="TEB customs service available by prior permission only",
                    effective_start=now - timedelta(days=7),
                    effective_end=now + timedelta(days=90),
                ),
            ],
            # ===== PHL TRACON =====
            "KPHL": [
                NOTAM(
                    notam_id="A0501/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.RUNWAY,
                    location=NOTAMLocation(facility_id="KPHL"),
                    text="!PHL 01/501 PHL RWY 09R/27L CLSD 0100-0600 DAILY FOR REHAB",
                    decoded_text="PHL runway 09R/27L closed 0100-0600 daily for rehabilitation",
                    effective_start=now - timedelta(days=14),
                    effective_end=now + timedelta(days=60),
                    schedule="0100-0600 DAILY",
                    runway_status=RunwayStatus(runway_id="09R/27L", is_closed=True),
                ),
                NOTAM(
                    notam_id="A0502/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.NAV,
                    location=NOTAMLocation(facility_id="KPHL"),
                    text="!PHL 01/502 PHL VOR/DME UNUSABLE 090-180 BEYOND 20NM BELOW 3000",
                    decoded_text="PHL VOR/DME unusable 090-180 degrees beyond 20nm below 3000ft",
                    effective_start=now - timedelta(days=60),
                    effective_end=now + timedelta(days=180),
                ),
                NOTAM(
                    notam_id="A0503/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.SID,
                    location=NOTAMLocation(facility_id="KPHL"),
                    text="!FDC 4/0503 PHL PODDY THREE DEPARTURE NA EXCEPT FOR ACFT EQUIPPED RNAV",
                    decoded_text="PHL PODDY THREE departure not authorized except for aircraft equipped RNAV",
                    effective_start=now - timedelta(days=30),
                    effective_end=now + timedelta(days=365),
                    purpose=NOTAMPurpose.IFR,
                ),
            ],
            # ===== MIDWEST TRACONs =====
            "KDTW": [
                NOTAM(
                    notam_id="A0601/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.RUNWAY,
                    location=NOTAMLocation(facility_id="KDTW"),
                    text="!DTW 01/601 DTW RWY 04L/22R REDUCED LENGTH 10500FT FOR CONST",
                    decoded_text="DTW runway 04L/22R reduced length 10500ft for construction",
                    effective_start=now - timedelta(days=5),
                    effective_end=now + timedelta(days=30),
                ),
                NOTAM(
                    notam_id="A0602/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.TAXIWAY,
                    location=NOTAMLocation(facility_id="KDTW"),
                    text="!DTW 01/602 DTW TWY M CLSD BTN TWY L AND TWY N",
                    decoded_text="DTW taxiway M closed between taxiway L and taxiway N",
                    effective_start=now - timedelta(hours=48),
                    effective_end=now + timedelta(days=14),
                ),
            ],
            "KCLE": [
                NOTAM(
                    notam_id="A0701/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.NAV,
                    location=NOTAMLocation(facility_id="KCLE"),
                    text="!CLE 01/701 CLE ILS RWY 24L LOC UNUSABLE BEYOND 15 DEG LEFT OF CRS",
                    decoded_text="CLE ILS runway 24L localizer unusable beyond 15 degrees left of course",
                    effective_start=now - timedelta(days=10),
                    effective_end=now + timedelta(days=45),
                ),
                NOTAM(
                    notam_id="A0702/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.LIGHTING,
                    location=NOTAMLocation(facility_id="KCLE"),
                    text="!CLE 01/702 CLE RWY 06R MALSR OTS",
                    decoded_text="CLE runway 06R MALSR out of service",
                    effective_start=now - timedelta(hours=12),
                    effective_end=now + timedelta(days=7),
                ),
            ],
            "KPIT": [
                NOTAM(
                    notam_id="A0801/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.RUNWAY,
                    location=NOTAMLocation(facility_id="KPIT"),
                    text="!PIT 01/801 PIT RWY 10R/28L CLSD",
                    decoded_text="PIT runway 10R/28L closed",
                    effective_start=now - timedelta(days=2),
                    effective_end=now + timedelta(days=21),
                    runway_status=RunwayStatus(runway_id="10R/28L", is_closed=True),
                ),
            ],
            "KIND": [
                NOTAM(
                    notam_id="A0901/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.AERODROME,
                    location=NOTAMLocation(facility_id="KIND"),
                    text="!IND 01/901 IND AD BIRD ACTIVITY VICINITY OF RWY",
                    decoded_text="IND aerodrome bird activity in vicinity of runway",
                    effective_start=now - timedelta(hours=6),
                    effective_end=now + timedelta(hours=48),
                ),
            ],
            "KCMH": [
                NOTAM(
                    notam_id="A1001/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.LIGHTING,
                    location=NOTAMLocation(facility_id="KCMH"),
                    text="!CMH 01/1001 CMH RWY 10L PAPI OTS",
                    decoded_text="CMH runway 10L PAPI out of service",
                    effective_start=now - timedelta(hours=24),
                    effective_end=now + timedelta(days=5),
                ),
            ],
            "KBUF": [
                NOTAM(
                    notam_id="A1101/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.RUNWAY,
                    location=NOTAMLocation(facility_id="KBUF"),
                    text="!BUF 01/1101 BUF RWY 05/23 WIDTH RESTRICTED TO 100FT",
                    decoded_text="BUF runway 05/23 width restricted to 100ft",
                    effective_start=now - timedelta(days=7),
                    effective_end=now + timedelta(days=30),
                ),
            ],
            # ===== GA/Satellite Airports =====
            "KFRG": [
                NOTAM(
                    notam_id="A1201/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.LIGHTING,
                    location=NOTAMLocation(facility_id="KFRG"),
                    text="!FRG 01/1201 FRG RWY 14 VASI OTS",
                    decoded_text="FRG runway 14 VASI out of service",
                    effective_start=now - timedelta(hours=48),
                    effective_end=now + timedelta(days=14),
                ),
            ],
            "KHPN": [
                NOTAM(
                    notam_id="A1301/24",
                    notam_type=NOTAMType.NEW,
                    category=NOTAMCategory.RUNWAY,
                    location=NOTAMLocation(facility_id="KHPN"),
                    text="!HPN 01/1301 HPN RWY 11/29 CLSD",
                    decoded_text="HPN runway 11/29 closed",
                    effective_start=now - timedelta(days=1),
                    effective_end=now + timedelta(days=10),
                    runway_status=RunwayStatus(runway_id="11/29", is_closed=True),
                ),
            ],
        }

        return notams_db.get(facility_id, [])

    async def get_route_notams(
        self,
        departure: str,
        arrival: str,
        route_fixes: Optional[list[str]] = None,
    ) -> dict[str, list[NOTAM]]:
        """
        Get NOTAMs for a flight route.

        Args:
            departure: Departure airport ICAO
            arrival: Arrival airport ICAO
            route_fixes: List of fixes/navaids along route

        Returns:
            Dict of facility_id -> NOTAMs
        """
        result: dict[str, list[NOTAM]] = {}

        # Get departure and arrival NOTAMs
        result[departure.upper()] = await self.get_notams(departure)
        result[arrival.upper()] = await self.get_notams(arrival)

        # Get NOTAMs for route fixes
        if route_fixes:
            for fix in route_fixes:
                # Only fetch for 4-letter identifiers (likely airports)
                if len(fix) == 4:
                    notams = await self.get_notams(fix)
                    if notams:
                        result[fix.upper()] = notams

        return result

    def get_runway_closures(self, facility_id: str) -> list[NOTAM]:
        """Get runway closure NOTAMs for a facility."""
        notams = self.cache.get_notams(facility_id.upper())
        return [n for n in notams if n.is_runway_closure and n.is_active]

    def get_tfrs(self) -> list[NOTAM]:
        """Get all cached TFRs."""
        tfrs = []
        for notams in self.cache.notams.values():
            tfrs.extend([n for n in notams if n.is_tfr and n.is_active])
        return tfrs

    def is_airport_open(self, facility_id: str) -> bool:
        """Check if airport is open (no closure NOTAM)."""
        notams = self.cache.get_notams(facility_id.upper())
        return not any(n.is_airport_closure and n.is_active for n in notams)

    def get_closed_runways(self, facility_id: str) -> list[str]:
        """Get list of closed runway IDs."""
        closures = self.get_runway_closures(facility_id)
        return [
            n.runway_status.runway_id
            for n in closures
            if n.runway_status and n.runway_status.runway_id
        ]

    async def start_polling(self) -> None:
        """Start automatic NOTAM polling."""
        if self._polling:
            return

        self._polling = True
        self._poll_task = asyncio.create_task(self._poll_loop())
        logger.info("NOTAM polling started")

    async def stop_polling(self) -> None:
        """Stop automatic NOTAM polling."""
        self._polling = False
        if self._poll_task:
            self._poll_task.cancel()
            try:
                await self._poll_task
            except asyncio.CancelledError:
                pass
        logger.info("NOTAM polling stopped")

    async def _poll_loop(self) -> None:
        """NOTAM polling loop."""
        while self._polling:
            try:
                for facility in self.facilities:
                    await self.get_notams(facility, use_cache=False)
                    await asyncio.sleep(1)  # Rate limit

                await asyncio.sleep(self.poll_interval_sec)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"NOTAM poll error: {e}")
                await asyncio.sleep(60)


@dataclass
class NOTAMBriefing:
    """
    A pilot NOTAM briefing for a flight.

    Summarizes relevant NOTAMs for departure, arrival, and route.
    """

    departure: str
    arrival: str
    briefing_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # NOTAMs by category
    departure_notams: list[NOTAM] = field(default_factory=list)
    arrival_notams: list[NOTAM] = field(default_factory=list)
    enroute_notams: list[NOTAM] = field(default_factory=list)
    tfrs: list[NOTAM] = field(default_factory=list)

    # Summary flags
    departure_runway_closures: list[str] = field(default_factory=list)
    arrival_runway_closures: list[str] = field(default_factory=list)
    has_significant_notams: bool = False

    def generate_text(self) -> str:
        """Generate text briefing."""
        lines = [
            "*** SIMULATED NOTAMS - NOT FOR OPERATIONAL USE ***",
            "*** For real NOTAMs: https://notams.aim.faa.gov ***",
            "",
            f"NOTAM BRIEFING",
            f"Route: {self.departure} to {self.arrival}",
            f"Time: {self.briefing_time.strftime('%Y-%m-%d %H:%MZ')}",
            "",
        ]

        # Departure
        lines.append(f"=== DEPARTURE: {self.departure} ===")
        if self.departure_runway_closures:
            lines.append(f"CLOSED RUNWAYS: {', '.join(self.departure_runway_closures)}")
        if self.departure_notams:
            for notam in self.departure_notams[:5]:
                lines.append(f"  - {notam.decoded_text[:80]}")
        else:
            lines.append("  No significant NOTAMs")
        lines.append("")

        # Arrival
        lines.append(f"=== ARRIVAL: {self.arrival} ===")
        if self.arrival_runway_closures:
            lines.append(f"CLOSED RUNWAYS: {', '.join(self.arrival_runway_closures)}")
        if self.arrival_notams:
            for notam in self.arrival_notams[:5]:
                lines.append(f"  - {notam.decoded_text[:80]}")
        else:
            lines.append("  No significant NOTAMs")
        lines.append("")

        # TFRs
        if self.tfrs:
            lines.append("=== TEMPORARY FLIGHT RESTRICTIONS ===")
            for tfr in self.tfrs:
                lines.append(f"  - {tfr.text[:100]}")
            lines.append("")

        # Enroute
        if self.enroute_notams:
            lines.append("=== ENROUTE ===")
            for notam in self.enroute_notams[:5]:
                lines.append(f"  - {notam.decoded_text[:80]}")

        return "\n".join(lines)
