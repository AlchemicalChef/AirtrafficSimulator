"""
Aviation Weather Center (AWC) API client.

Fetches real-time weather data from aviationweather.gov including
METAR, TAF, PIREPs, SIGMETs, and AIRMETs.
"""

from __future__ import annotations

import asyncio
import logging
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlencode

import aiohttp

from atcsim.data.schemas.weather import (
    METAR,
    TAF,
    TAFPeriod,
    PIREP,
    SIGMET,
    AIRMET,
    WindsAloft,
    WeatherSummary,
    Wind,
    Visibility,
    CloudLayer,
    CloudType,
    WeatherCondition,
    WeatherPhenomenon,
    WeatherIntensity,
    TurbulenceIntensity,
    IcingIntensity,
    IcingType,
    SigmetType,
    FlightCategory,
    SIGMETArea,
)


logger = logging.getLogger(__name__)


# AWC API base URL
AWC_API_BASE = "https://aviationweather.gov/api/data"


class METARParser:
    """Parser for METAR strings."""

    # Cloud cover patterns
    CLOUD_PATTERN = re.compile(
        r"(SKC|CLR|FEW|SCT|BKN|OVC|VV)(\d{3})(CB|TCU)?"
    )

    # Wind pattern
    WIND_PATTERN = re.compile(
        r"(\d{3}|VRB)(\d{2,3})(G(\d{2,3}))?KT"
    )

    # Visibility pattern (statute miles)
    VIS_PATTERN = re.compile(
        r"(\d+)?\s*((\d)/(\d))?\s*SM"
    )

    # Weather phenomena
    WX_PATTERN = re.compile(
        r"(\+|-|VC)?(MI|PR|BC|DR|BL|SH|TS|FZ)?"
        r"(DZ|RA|SN|SG|IC|PL|GR|GS|UP|BR|FG|FU|VA|DU|SA|HZ|PY|PO|SQ|FC|SS|DS)+"
    )

    # Temperature pattern
    TEMP_PATTERN = re.compile(
        r"(M)?(\d{2})/(M)?(\d{2})"
    )

    # Altimeter pattern
    ALT_PATTERN = re.compile(
        r"A(\d{4})"
    )

    @classmethod
    def parse(cls, raw_text: str) -> METAR:
        """Parse a raw METAR string into a METAR object."""
        metar = METAR(raw_text=raw_text)

        parts = raw_text.split()
        if not parts:
            return metar

        idx = 0

        # Check for METAR/SPECI prefix
        if parts[idx] in ("METAR", "SPECI"):
            metar.is_speci = parts[idx] == "SPECI"
            idx += 1

        # Station ID
        if idx < len(parts) and len(parts[idx]) == 4:
            metar.station_id = parts[idx]
            idx += 1

        # Time
        if idx < len(parts) and parts[idx].endswith("Z"):
            time_str = parts[idx]
            try:
                day = int(time_str[:2])
                hour = int(time_str[2:4])
                minute = int(time_str[4:6])
                now = datetime.now(timezone.utc)
                metar.observation_time = now.replace(
                    day=day, hour=hour, minute=minute, second=0, microsecond=0
                )
            except (ValueError, IndexError):
                pass
            idx += 1

        # AUTO/COR
        while idx < len(parts) and parts[idx] in ("AUTO", "COR"):
            if parts[idx] == "AUTO":
                metar.is_auto = True
            elif parts[idx] == "COR":
                metar.is_corrected = True
            idx += 1

        # Wind
        while idx < len(parts):
            wind_match = cls.WIND_PATTERN.match(parts[idx])
            if wind_match:
                direction = None if wind_match.group(1) == "VRB" else int(wind_match.group(1))
                speed = int(wind_match.group(2))
                gust = int(wind_match.group(4)) if wind_match.group(4) else None
                metar.wind = Wind(
                    direction_degrees=direction,
                    speed_kt=speed,
                    gust_kt=gust,
                )
                idx += 1
                break
            idx += 1
            if idx > 10:  # Safety limit
                break

        # Reset and look for visibility, clouds, weather
        for i, part in enumerate(parts[idx:], idx):
            # Visibility
            vis_match = cls.VIS_PATTERN.match(part)
            if vis_match and metar.visibility is None:
                whole = int(vis_match.group(1)) if vis_match.group(1) else 0
                if vis_match.group(3) and vis_match.group(4):
                    frac = int(vis_match.group(3)) / int(vis_match.group(4))
                else:
                    frac = 0
                metar.visibility = Visibility(statute_miles=whole + frac)
                continue

            # P6SM = greater than 6 SM
            if part == "P6SM":
                metar.visibility = Visibility(statute_miles=10.0)
                continue

            # Clouds
            cloud_match = cls.CLOUD_PATTERN.match(part)
            if cloud_match:
                coverage = CloudType(cloud_match.group(1))
                base = int(cloud_match.group(2)) * 100
                cloud_type = cloud_match.group(3)
                metar.clouds.append(CloudLayer(
                    coverage=coverage,
                    base_ft_agl=base,
                    cloud_type=cloud_type,
                ))
                continue

            # Weather phenomena
            wx_match = cls.WX_PATTERN.match(part)
            if wx_match:
                intensity_str = wx_match.group(1) or ""
                descriptor = wx_match.group(2)
                phenomena_str = wx_match.group(3)

                intensity = WeatherIntensity.MODERATE
                if intensity_str == "-":
                    intensity = WeatherIntensity.LIGHT
                elif intensity_str == "+":
                    intensity = WeatherIntensity.HEAVY
                elif intensity_str == "VC":
                    intensity = WeatherIntensity.VICINITY

                phenomena = []
                # Parse phenomena in pairs of characters
                for j in range(0, len(phenomena_str), 2):
                    phenom_code = phenomena_str[j:j+2]
                    try:
                        phenomena.append(WeatherPhenomenon(phenom_code))
                    except ValueError:
                        pass

                if phenomena:
                    metar.weather.append(WeatherCondition(
                        phenomena=phenomena,
                        intensity=intensity,
                        descriptor=descriptor,
                    ))
                continue

            # Temperature/Dewpoint
            temp_match = cls.TEMP_PATTERN.match(part)
            if temp_match:
                temp = int(temp_match.group(2))
                if temp_match.group(1):  # M prefix = negative
                    temp = -temp
                dew = int(temp_match.group(4))
                if temp_match.group(3):
                    dew = -dew
                metar.temperature_c = temp
                metar.dewpoint_c = dew
                continue

            # Altimeter
            alt_match = cls.ALT_PATTERN.match(part)
            if alt_match:
                metar.altimeter_inhg = int(alt_match.group(1)) / 100.0
                continue

            # Remarks section
            if part == "RMK":
                metar.remarks = " ".join(parts[i+1:])
                break

        return metar


class TAFParser:
    """Parser for TAF strings."""

    @classmethod
    def parse(cls, raw_text: str) -> TAF:
        """Parse a raw TAF string into a TAF object."""
        taf = TAF(raw_text=raw_text)

        lines = raw_text.replace("\n", " ").split()
        if not lines:
            return taf

        idx = 0

        # TAF prefix
        if lines[idx] == "TAF":
            idx += 1

        # AMD/COR
        if idx < len(lines) and lines[idx] in ("AMD", "COR"):
            if lines[idx] == "AMD":
                taf.is_amended = True
            else:
                taf.is_corrected = True
            idx += 1

        # Station ID
        if idx < len(lines) and len(lines[idx]) == 4:
            taf.station_id = lines[idx]
            idx += 1

        # Issue time
        if idx < len(lines) and lines[idx].endswith("Z"):
            try:
                time_str = lines[idx]
                day = int(time_str[:2])
                hour = int(time_str[2:4])
                minute = int(time_str[4:6])
                now = datetime.now(timezone.utc)
                taf.issue_time = now.replace(
                    day=day, hour=hour, minute=minute, second=0, microsecond=0
                )
            except (ValueError, IndexError):
                pass
            idx += 1

        # Valid period
        if idx < len(lines) and "/" in lines[idx]:
            try:
                valid_str = lines[idx]
                start_day = int(valid_str[:2])
                start_hour = int(valid_str[2:4])
                end_day = int(valid_str[5:7])
                end_hour = int(valid_str[7:9])

                now = datetime.now(timezone.utc)
                taf.valid_from = now.replace(
                    day=start_day, hour=start_hour, minute=0, second=0, microsecond=0
                )
                taf.valid_to = now.replace(
                    day=end_day, hour=end_hour, minute=0, second=0, microsecond=0
                )
                if taf.valid_to < taf.valid_from:
                    # Crosses month boundary
                    taf.valid_to = taf.valid_to.replace(
                        month=taf.valid_to.month + 1 if taf.valid_to.month < 12 else 1
                    )
            except (ValueError, IndexError):
                pass
            idx += 1

        # Parse forecast periods (simplified - just store raw for now)
        # Full TAF parsing is complex due to FM, TEMPO, BECMG, PROB groups

        return taf


class PIREPParser:
    """Parser for PIREP strings."""

    @classmethod
    def parse(cls, raw_text: str) -> PIREP:
        """Parse a raw PIREP string into a PIREP object."""
        pirep = PIREP(raw_text=raw_text)

        # PIREPs are complex with variable format
        # /OV location /TM time /FL altitude /TP aircraft /SK sky /WX weather
        # /TA temp /WV wind /TB turbulence /IC icing /RM remarks

        parts = raw_text.split("/")

        for part in parts:
            part = part.strip()
            if not part:
                continue

            if part.startswith("UA") or part.startswith("UUA"):
                pirep.is_urgent = part.startswith("UUA")
            elif part.startswith("OV "):
                pirep.location = part[3:].strip()
            elif part.startswith("FL"):
                try:
                    fl_str = part[2:].strip()
                    if fl_str.isdigit():
                        pirep.altitude_ft = int(fl_str) * 100
                except ValueError:
                    pass
            elif part.startswith("TP "):
                pirep.aircraft_type = part[3:].strip()
            elif part.startswith("TB "):
                tb_str = part[3:].strip().upper()
                if "SEV" in tb_str or "EXTREME" in tb_str:
                    pirep.turbulence_intensity = TurbulenceIntensity.SEVERE
                elif "MOD" in tb_str:
                    pirep.turbulence_intensity = TurbulenceIntensity.MODERATE
                elif "LGT" in tb_str:
                    pirep.turbulence_intensity = TurbulenceIntensity.LIGHT
            elif part.startswith("IC "):
                ic_str = part[3:].strip().upper()
                if "SEV" in ic_str:
                    pirep.icing_intensity = IcingIntensity.SEVERE
                elif "MOD" in ic_str:
                    pirep.icing_intensity = IcingIntensity.MODERATE
                elif "LGT" in ic_str:
                    pirep.icing_intensity = IcingIntensity.LIGHT
                elif "TRC" in ic_str or "TRACE" in ic_str:
                    pirep.icing_intensity = IcingIntensity.TRACE

                if "RIME" in ic_str:
                    pirep.icing_type = IcingType.RIME
                elif "CLR" in ic_str or "CLEAR" in ic_str:
                    pirep.icing_type = IcingType.CLEAR
                elif "MXD" in ic_str or "MIXED" in ic_str:
                    pirep.icing_type = IcingType.MIXED
            elif part.startswith("RM "):
                pirep.remarks = part[3:].strip()

        return pirep


@dataclass
class WeatherCache:
    """
    Cache for weather data with TTL support.
    """

    # METAR cache (by station)
    metars: dict[str, METAR] = field(default_factory=dict)
    metar_ttl_sec: int = 300  # 5 minutes

    # TAF cache
    tafs: dict[str, TAF] = field(default_factory=dict)
    taf_ttl_sec: int = 1800  # 30 minutes

    # PIREP cache (list, not by station)
    pireps: list[PIREP] = field(default_factory=list)
    pirep_ttl_sec: int = 3600  # 1 hour

    # SIGMET cache
    sigmets: list[SIGMET] = field(default_factory=list)
    sigmet_ttl_sec: int = 1800  # 30 minutes

    # AIRMET cache
    airmets: list[AIRMET] = field(default_factory=list)
    airmet_ttl_sec: int = 1800  # 30 minutes

    # Winds aloft cache
    winds_aloft: dict[str, WindsAloft] = field(default_factory=dict)
    winds_ttl_sec: int = 3600  # 1 hour

    def get_metar(self, station_id: str) -> Optional[METAR]:
        """Get cached METAR if still valid."""
        metar = self.metars.get(station_id.upper())
        if metar:
            age = (datetime.now(timezone.utc) - metar.fetched_at).total_seconds()
            if age <= self.metar_ttl_sec:
                return metar
        return None

    def set_metar(self, metar: METAR) -> None:
        """Cache a METAR."""
        metar.fetched_at = datetime.now(timezone.utc)
        self.metars[metar.station_id.upper()] = metar

    def get_taf(self, station_id: str) -> Optional[TAF]:
        """Get cached TAF if still valid."""
        taf = self.tafs.get(station_id.upper())
        if taf:
            age = (datetime.now(timezone.utc) - taf.fetched_at).total_seconds()
            if age <= self.taf_ttl_sec:
                return taf
        return None

    def set_taf(self, taf: TAF) -> None:
        """Cache a TAF."""
        taf.fetched_at = datetime.now(timezone.utc)
        self.tafs[taf.station_id.upper()] = taf

    def get_pireps(
        self,
        lat: Optional[float] = None,
        lon: Optional[float] = None,
        radius_nm: float = 100,
    ) -> list[PIREP]:
        """Get cached PIREPs, optionally filtered by location."""
        now = datetime.now(timezone.utc)
        valid_pireps = [
            p for p in self.pireps
            if (now - p.fetched_at).total_seconds() <= self.pirep_ttl_sec
        ]
        self.pireps = valid_pireps

        # Filter by location if lat/lon provided
        if lat is not None and lon is not None:
            filtered = []
            for pirep in valid_pireps:
                if pirep.latitude is not None and pirep.longitude is not None:
                    distance = self._haversine_distance_nm(
                        lat, lon, pirep.latitude, pirep.longitude
                    )
                    if distance <= radius_nm:
                        filtered.append(pirep)
            return filtered

        return valid_pireps

    @staticmethod
    def _haversine_distance_nm(
        lat1: float, lon1: float, lat2: float, lon2: float
    ) -> float:
        """Calculate great-circle distance between two points in nautical miles."""
        lat1_rad = math.radians(lat1)
        lat2_rad = math.radians(lat2)
        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)

        a = (
            math.sin(dlat / 2) ** 2
            + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon / 2) ** 2
        )
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

        # Earth radius in nautical miles
        r_nm = 3440.065
        return r_nm * c

    def add_pireps(self, pireps: list[PIREP]) -> None:
        """Add PIREPs to cache."""
        now = datetime.now(timezone.utc)
        for pirep in pireps:
            pirep.fetched_at = now
        self.pireps.extend(pireps)

    def get_sigmets(self) -> list[SIGMET]:
        """Get cached SIGMETs that are still valid."""
        now = datetime.now(timezone.utc)
        valid_sigmets = [
            s for s in self.sigmets
            if (now - s.fetched_at).total_seconds() <= self.sigmet_ttl_sec
            and s.is_active
        ]
        self.sigmets = valid_sigmets
        return valid_sigmets

    def set_sigmets(self, sigmets: list[SIGMET]) -> None:
        """Replace SIGMET cache."""
        now = datetime.now(timezone.utc)
        for sigmet in sigmets:
            sigmet.fetched_at = now
        self.sigmets = sigmets

    def clear(self) -> None:
        """Clear all cached data."""
        self.metars.clear()
        self.tafs.clear()
        self.pireps.clear()
        self.sigmets.clear()
        self.airmets.clear()
        self.winds_aloft.clear()


class AWCClient:
    """
    Aviation Weather Center API client.

    Fetches weather data from aviationweather.gov API.
    """

    def __init__(
        self,
        cache: Optional[WeatherCache] = None,
        timeout_sec: float = 30.0,
    ):
        """
        Initialize AWC client.

        Args:
            cache: Weather cache instance (creates new if None)
            timeout_sec: Request timeout in seconds
        """
        self.cache = cache or WeatherCache()
        self.timeout = aiohttp.ClientTimeout(total=timeout_sec)
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create HTTP session."""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=self.timeout)
        return self._session

    async def close(self) -> None:
        """Close the HTTP session."""
        if self._session and not self._session.closed:
            await self._session.close()

    async def _fetch(self, endpoint: str, params: dict) -> str:
        """Fetch data from AWC API."""
        session = await self._get_session()
        url = f"{AWC_API_BASE}/{endpoint}?{urlencode(params)}"

        try:
            async with session.get(url) as response:
                if response.status == 200:
                    return await response.text()
                else:
                    logger.warning(f"AWC API error: {response.status} for {url}")
                    return ""
        except aiohttp.ClientError as e:
            logger.error(f"AWC API request failed: {e}")
            return ""
        except asyncio.TimeoutError:
            logger.error(f"AWC API request timed out: {url}")
            return ""

    async def get_metar(
        self,
        station_id: str,
        use_cache: bool = True,
    ) -> Optional[METAR]:
        """
        Get current METAR for a station.

        Args:
            station_id: ICAO station ID (e.g., "KJFK")
            use_cache: Whether to use cached data

        Returns:
            METAR object or None if unavailable
        """
        station_id = station_id.upper()

        # Check cache
        if use_cache:
            cached = self.cache.get_metar(station_id)
            if cached:
                logger.debug(f"METAR cache hit for {station_id}")
                return cached

        # Fetch from API
        params = {
            "ids": station_id,
            "format": "raw",
            "taf": "false",
            "hours": "1",
        }

        data = await self._fetch("metar", params)
        if not data:
            return None

        # Parse the first METAR line
        lines = [line.strip() for line in data.strip().split("\n") if line.strip()]
        if not lines:
            return None

        metar = METARParser.parse(lines[0])
        self.cache.set_metar(metar)

        logger.info(f"Fetched METAR for {station_id}: {metar.flight_category.name}")
        return metar

    async def get_metars(
        self,
        station_ids: list[str],
        use_cache: bool = True,
    ) -> dict[str, METAR]:
        """
        Get METARs for multiple stations.

        Args:
            station_ids: List of ICAO station IDs
            use_cache: Whether to use cached data

        Returns:
            Dict of station_id -> METAR
        """
        results: dict[str, METAR] = {}
        stations_to_fetch = []

        # Check cache first
        if use_cache:
            for station_id in station_ids:
                cached = self.cache.get_metar(station_id.upper())
                if cached:
                    results[station_id.upper()] = cached
                else:
                    stations_to_fetch.append(station_id.upper())
        else:
            stations_to_fetch = [s.upper() for s in station_ids]

        if not stations_to_fetch:
            return results

        # Fetch remaining from API
        params = {
            "ids": ",".join(stations_to_fetch),
            "format": "raw",
            "taf": "false",
            "hours": "1",
        }

        data = await self._fetch("metar", params)
        if not data:
            return results

        # Parse each METAR line
        for line in data.strip().split("\n"):
            line = line.strip()
            if not line:
                continue

            metar = METARParser.parse(line)
            if metar.station_id:
                self.cache.set_metar(metar)
                results[metar.station_id] = metar

        logger.info(f"Fetched {len(results)} METARs")
        return results

    async def get_taf(
        self,
        station_id: str,
        use_cache: bool = True,
    ) -> Optional[TAF]:
        """
        Get TAF for a station.

        Args:
            station_id: ICAO station ID
            use_cache: Whether to use cached data

        Returns:
            TAF object or None if unavailable
        """
        station_id = station_id.upper()

        # Check cache
        if use_cache:
            cached = self.cache.get_taf(station_id)
            if cached:
                logger.debug(f"TAF cache hit for {station_id}")
                return cached

        # Fetch from API
        params = {
            "ids": station_id,
            "format": "raw",
        }

        data = await self._fetch("taf", params)
        if not data:
            return None

        # Parse the TAF
        taf = TAFParser.parse(data.strip())
        if taf.station_id:
            self.cache.set_taf(taf)
            logger.info(f"Fetched TAF for {station_id}")

        return taf

    async def get_pireps(
        self,
        lat: Optional[float] = None,
        lon: Optional[float] = None,
        radius_nm: float = 200,
        hours: int = 2,
    ) -> list[PIREP]:
        """
        Get PIREPs for an area.

        Args:
            lat: Center latitude (optional)
            lon: Center longitude (optional)
            radius_nm: Search radius in nautical miles
            hours: Hours of PIREPs to fetch

        Returns:
            List of PIREP objects
        """
        params = {
            "format": "raw",
            "age": hours,
        }

        if lat is not None and lon is not None:
            params["bbox"] = f"{lon-5},{lat-5},{lon+5},{lat+5}"

        data = await self._fetch("pirep", params)
        if not data:
            return []

        pireps = []
        for line in data.strip().split("\n"):
            line = line.strip()
            if not line:
                continue

            pirep = PIREPParser.parse(line)
            pireps.append(pirep)

        self.cache.add_pireps(pireps)
        logger.info(f"Fetched {len(pireps)} PIREPs")

        return pireps

    async def get_sigmets(
        self,
        hazard: Optional[str] = None,  # convective, turb, ice, etc.
    ) -> list[SIGMET]:
        """
        Get current SIGMETs.

        Args:
            hazard: Filter by hazard type

        Returns:
            List of SIGMET objects
        """
        params = {
            "format": "raw",
        }

        if hazard:
            params["hazard"] = hazard

        data = await self._fetch("sigmet", params)
        if not data:
            return []

        # Parse SIGMETs (simplified)
        sigmets = []
        for line in data.strip().split("\n\n"):
            line = line.strip()
            if not line:
                continue

            sigmet = SIGMET(
                raw_text=line,
                hazard=line[:100] if len(line) > 100 else line,
            )

            # Determine type from content
            if "CONVECTIVE" in line.upper():
                sigmet.sigmet_type = SigmetType.CONVECTIVE
            elif "TURB" in line.upper():
                sigmet.sigmet_type = SigmetType.NON_CONVECTIVE
            elif "ICE" in line.upper() or "ICG" in line.upper():
                sigmet.sigmet_type = SigmetType.NON_CONVECTIVE

            sigmets.append(sigmet)

        self.cache.set_sigmets(sigmets)
        logger.info(f"Fetched {len(sigmets)} SIGMETs")

        return sigmets

    async def get_airmets(self) -> list[AIRMET]:
        """
        Get current AIRMETs.

        Returns:
            List of AIRMET objects
        """
        params = {
            "format": "raw",
        }

        data = await self._fetch("airmet", params)
        if not data:
            return []

        # Parse AIRMETs (simplified)
        airmets = []
        for line in data.strip().split("\n\n"):
            line = line.strip()
            if not line:
                continue

            airmet = AIRMET(
                raw_text=line,
                hazard=line[:100] if len(line) > 100 else line,
            )

            # Determine type from content
            if "SIERRA" in line.upper() or "IFR" in line.upper():
                airmet.airmet_type = SigmetType.AIRMET_SIERRA
            elif "TANGO" in line.upper() or "TURB" in line.upper():
                airmet.airmet_type = SigmetType.AIRMET_TANGO
            elif "ZULU" in line.upper() or "ICE" in line.upper():
                airmet.airmet_type = SigmetType.AIRMET_ZULU

            airmets.append(airmet)

        logger.info(f"Fetched {len(airmets)} AIRMETs")

        return airmets

    async def get_weather_summary(
        self,
        station_id: str,
        include_pireps: bool = True,
        include_sigmets: bool = True,
    ) -> WeatherSummary:
        """
        Get comprehensive weather summary for a station.

        Args:
            station_id: ICAO station ID
            include_pireps: Include recent PIREPs
            include_sigmets: Include active SIGMETs/AIRMETs

        Returns:
            WeatherSummary object
        """
        summary = WeatherSummary(station_id=station_id.upper())

        # Fetch data concurrently
        tasks = [
            self.get_metar(station_id),
            self.get_taf(station_id),
        ]

        if include_sigmets:
            tasks.append(self.get_sigmets())
            tasks.append(self.get_airmets())

        if include_pireps:
            tasks.append(self.get_pireps())

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Process results
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.warning(f"Weather fetch failed: {result}")
                continue

            if i == 0 and isinstance(result, METAR):
                summary.metar = result
            elif i == 1 and isinstance(result, TAF):
                summary.taf = result
            elif i == 2 and isinstance(result, list):
                summary.sigmets = [s for s in result if isinstance(s, SIGMET)]
            elif i == 3 and isinstance(result, list):
                summary.airmets = [a for a in result if isinstance(a, AIRMET)]
            elif i == 4 and isinstance(result, list):
                summary.pireps = [p for p in result if isinstance(p, PIREP)]

        # Assess conditions
        summary.assess_conditions()

        return summary


class WeatherService:
    """
    High-level weather service for the simulator.

    Provides automatic polling, caching, and weather impact assessment.
    """

    def __init__(
        self,
        poll_interval_sec: float = 300.0,  # 5 minutes
        stations: Optional[list[str]] = None,
    ):
        """
        Initialize weather service.

        Args:
            poll_interval_sec: Automatic poll interval
            stations: List of stations to monitor
        """
        self.poll_interval = poll_interval_sec
        self.stations = stations or []
        self.cache = WeatherCache()
        self.client = AWCClient(cache=self.cache)

        self._polling = False
        self._poll_task: Optional[asyncio.Task] = None

        # Callbacks for weather updates
        self._update_callbacks: list = []

    def add_station(self, station_id: str) -> None:
        """Add a station to monitor."""
        station_id = station_id.upper()
        if station_id not in self.stations:
            self.stations.append(station_id)

    def remove_station(self, station_id: str) -> None:
        """Remove a station from monitoring."""
        station_id = station_id.upper()
        if station_id in self.stations:
            self.stations.remove(station_id)

    def on_weather_update(self, callback) -> None:
        """Register callback for weather updates."""
        self._update_callbacks.append(callback)

    async def start_polling(self) -> None:
        """Start automatic weather polling."""
        if self._polling:
            return

        self._polling = True
        self._poll_task = asyncio.create_task(self._poll_loop())
        logger.info("Weather polling started")

    async def stop_polling(self) -> None:
        """Stop automatic weather polling."""
        self._polling = False
        if self._poll_task:
            self._poll_task.cancel()
            try:
                await self._poll_task
            except asyncio.CancelledError:
                pass
        logger.info("Weather polling stopped")

    async def _poll_loop(self) -> None:
        """Weather polling loop."""
        while self._polling:
            try:
                await self._poll_weather()
                await asyncio.sleep(self.poll_interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Weather poll error: {e}")
                await asyncio.sleep(60)  # Retry after 1 minute on error

    async def _poll_weather(self) -> None:
        """Poll weather for all monitored stations."""
        if not self.stations:
            return

        # Fetch METARs for all stations
        metars = await self.client.get_metars(self.stations)

        # Notify callbacks
        for callback in self._update_callbacks:
            try:
                callback(metars)
            except Exception as e:
                logger.error(f"Weather callback error: {e}")

    async def get_current_metar(self, station_id: str) -> Optional[METAR]:
        """Get current METAR for a station."""
        return await self.client.get_metar(station_id)

    async def get_current_taf(self, station_id: str) -> Optional[TAF]:
        """Get current TAF for a station."""
        return await self.client.get_taf(station_id)

    async def get_summary(self, station_id: str) -> WeatherSummary:
        """Get comprehensive weather summary."""
        return await self.client.get_weather_summary(station_id)

    async def close(self) -> None:
        """Clean up resources."""
        await self.stop_polling()
        await self.client.close()
