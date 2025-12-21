"""
Automatic Terminal Information Service (ATIS) management.

ATIS provides continuous broadcast of routine airport information
including weather, active runways, and operational NOTAMs.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Any, Callable, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from atcsim.data.schemas.weather import METAR


logger = logging.getLogger(__name__)


# NATO phonetic alphabet for ATIS letters
PHONETIC_ALPHABET = [
    "ALPHA", "BRAVO", "CHARLIE", "DELTA", "ECHO", "FOXTROT",
    "GOLF", "HOTEL", "INDIA", "JULIET", "KILO", "LIMA",
    "MIKE", "NOVEMBER", "OSCAR", "PAPA", "QUEBEC", "ROMEO",
    "SIERRA", "TANGO", "UNIFORM", "VICTOR", "WHISKEY",
    "XRAY", "YANKEE", "ZULU"
]


class ApproachType(Enum):
    """Types of instrument approaches in use."""

    ILS = auto()  # ILS approach
    RNAV = auto()  # RNAV/GPS approach
    VOR = auto()  # VOR approach
    NDB = auto()  # NDB approach
    VISUAL = auto()  # Visual approach
    LDA = auto()  # Localizer-type directional aid
    LOC = auto()  # Localizer only
    RNP = auto()  # Required Navigation Performance


@dataclass
class RunwayConfiguration:
    """Active runway configuration for an airport."""

    arrival_runways: list[str] = field(default_factory=list)
    departure_runways: list[str] = field(default_factory=list)
    approaches_in_use: dict[str, ApproachType] = field(default_factory=dict)
    land_and_hold_short: list[tuple[str, str]] = field(default_factory=list)  # (runway, hold point)

    def __str__(self) -> str:
        arrivals = ", ".join(self.arrival_runways) or "NONE"
        departures = ", ".join(self.departure_runways) or "NONE"
        return f"Arrivals: {arrivals} | Departures: {departures}"


@dataclass
class ATISInformation:
    """
    ATIS broadcast information.

    Contains all information for a single ATIS broadcast cycle.
    """

    # ATIS identification
    airport_icao: str = ""
    information_letter: str = "A"  # A through Z
    issue_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Weather (from METAR)
    observation_time: Optional[datetime] = None
    wind_direction: Optional[int] = None  # Degrees magnetic
    wind_speed: Optional[int] = None  # Knots
    wind_gust: Optional[int] = None  # Knots
    wind_variable_from: Optional[int] = None
    wind_variable_to: Optional[int] = None
    visibility_sm: float = 10.0  # Statute miles
    weather_phenomena: list[str] = field(default_factory=list)
    ceiling_ft: Optional[int] = None
    sky_conditions: list[str] = field(default_factory=list)
    temperature_c: Optional[float] = None
    dewpoint_c: Optional[float] = None
    altimeter_inhg: Optional[float] = None

    # Runway configuration
    configuration: RunwayConfiguration = field(default_factory=RunwayConfiguration)

    # NOTAMs and remarks
    notams: list[str] = field(default_factory=list)
    remarks: list[str] = field(default_factory=list)

    # D-ATIS fields
    d_atis_available: bool = False

    @property
    def phonetic_letter(self) -> str:
        """Get NATO phonetic word for information letter."""
        idx = ord(self.information_letter.upper()) - ord('A')
        if 0 <= idx < len(PHONETIC_ALPHABET):
            return PHONETIC_ALPHABET[idx]
        return self.information_letter

    def generate_broadcast_text(self) -> str:
        """
        Generate the full ATIS broadcast text.

        Returns:
            Formatted ATIS broadcast string
        """
        lines = []

        # Header
        lines.append(
            f"{self.airport_icao} INFORMATION {self.phonetic_letter}"
        )

        # Observation time
        if self.observation_time:
            zulu_time = self.observation_time.strftime("%H%M")
            lines.append(f"{zulu_time} ZULU OBSERVATION")

        # Wind
        if self.wind_direction is not None and self.wind_speed is not None:
            wind_str = f"WIND {self.wind_direction:03d} AT {self.wind_speed}"
            if self.wind_gust:
                wind_str += f" GUSTING {self.wind_gust}"
            if self.wind_variable_from and self.wind_variable_to:
                wind_str += f" VARIABLE {self.wind_variable_from:03d} TO {self.wind_variable_to:03d}"
            lines.append(wind_str)
        elif self.wind_speed == 0:
            lines.append("WIND CALM")

        # Visibility
        if self.visibility_sm < 10:
            lines.append(f"VISIBILITY {self.visibility_sm} STATUTE MILES")
        else:
            lines.append("VISIBILITY ONE ZERO OR GREATER")

        # Weather
        if self.weather_phenomena:
            lines.append(" ".join(self.weather_phenomena))

        # Sky conditions
        if self.sky_conditions:
            sky_str = " ".join(self.sky_conditions)
            lines.append(f"SKY CONDITION {sky_str}")

        # Ceiling
        if self.ceiling_ft:
            lines.append(f"CEILING {self.ceiling_ft} FEET")

        # Temperature/Dewpoint
        if self.temperature_c is not None:
            temp_f = int(self.temperature_c * 9/5 + 32)
            lines.append(f"TEMPERATURE {temp_f}")
        if self.dewpoint_c is not None:
            dew_f = int(self.dewpoint_c * 9/5 + 32)
            lines.append(f"DEWPOINT {dew_f}")

        # Altimeter
        if self.altimeter_inhg:
            lines.append(f"ALTIMETER {self.altimeter_inhg:.2f}")

        # Runways
        if self.configuration.arrival_runways:
            arr_str = " ".join(f"RUNWAY {r}" for r in self.configuration.arrival_runways)
            lines.append(f"LANDING {arr_str}")

        if self.configuration.departure_runways:
            dep_str = " ".join(f"RUNWAY {r}" for r in self.configuration.departure_runways)
            lines.append(f"DEPARTING {dep_str}")

        # Approaches
        for runway, approach in self.configuration.approaches_in_use.items():
            lines.append(f"{approach.name} APPROACH IN USE RUNWAY {runway}")

        # NOTAMs
        for notam in self.notams[:5]:  # Limit to 5 NOTAMs
            lines.append(f"NOTICE TO AIR MISSIONS {notam}")

        # Remarks
        for remark in self.remarks[:3]:
            lines.append(remark)

        # Footer
        lines.append(
            f"ADVISE ON INITIAL CONTACT YOU HAVE INFORMATION {self.phonetic_letter}"
        )

        return ". ".join(lines) + "."

    def __repr__(self) -> str:
        return f"ATISInformation({self.airport_icao} Info {self.information_letter})"


class ATISManager:
    """
    Manages ATIS generation and updates for an airport.

    Automatically updates ATIS when:
    - Weather changes significantly
    - Runway configuration changes
    - Hourly cycle (minimum update)
    """

    def __init__(
        self,
        airport_icao: str,
        auto_update_interval: float = 3600.0,  # 1 hour default
    ):
        """
        Initialize ATIS manager.

        Args:
            airport_icao: ICAO code for the airport
            auto_update_interval: Seconds between automatic updates
        """
        self._airport_icao = airport_icao
        self._auto_update_interval = auto_update_interval

        self._current_atis: Optional[ATISInformation] = None
        self._letter_index = 0  # 0-25 for A-Z
        self._last_update_time: Optional[datetime] = None

        # Last known values for change detection
        self._last_metar: Optional["METAR"] = None
        self._last_configuration: Optional[RunwayConfiguration] = None

        # Callbacks
        self._on_atis_update: list[Callable[[ATISInformation], None]] = []

        # Statistics
        self._update_count = 0
        self._weather_updates = 0
        self._config_updates = 0

    @property
    def airport_icao(self) -> str:
        """Airport ICAO code."""
        return self._airport_icao

    @property
    def current_atis(self) -> Optional[ATISInformation]:
        """Current ATIS information."""
        return self._current_atis

    @property
    def current_letter(self) -> str:
        """Current ATIS letter."""
        return chr(ord('A') + self._letter_index)

    @property
    def current_phonetic(self) -> str:
        """Current ATIS phonetic letter."""
        return PHONETIC_ALPHABET[self._letter_index]

    def on_atis_update(self, callback: Callable[[ATISInformation], None]) -> None:
        """Register callback for ATIS updates."""
        self._on_atis_update.append(callback)

    def update_from_metar(
        self,
        metar: "METAR",
        configuration: Optional[RunwayConfiguration] = None,
        notams: Optional[list[str]] = None,
        remarks: Optional[list[str]] = None,
    ) -> ATISInformation:
        """
        Update ATIS from a new METAR observation.

        Args:
            metar: METAR weather observation
            configuration: Runway configuration (uses previous if None)
            notams: List of applicable NOTAMs
            remarks: Additional remarks

        Returns:
            New ATISInformation
        """
        # Check if significant change
        significant_change = self._has_significant_weather_change(metar)

        if configuration and configuration != self._last_configuration:
            significant_change = True
            self._config_updates += 1

        # Increment letter if significant change
        if significant_change and self._current_atis:
            self._increment_letter()
            self._weather_updates += 1

        # Use provided or last known configuration
        config = configuration or self._last_configuration or RunwayConfiguration()

        # Extract weather data
        wind_dir = None
        wind_speed = None
        wind_gust = None
        wind_var_from = None
        wind_var_to = None

        if metar.wind:
            wind_dir = metar.wind.direction_degrees
            wind_speed = metar.wind.speed_knots
            wind_gust = metar.wind.gust_knots
            if metar.wind.variable_from_degrees and metar.wind.variable_to_degrees:
                wind_var_from = metar.wind.variable_from_degrees
                wind_var_to = metar.wind.variable_to_degrees

        visibility = 10.0
        if metar.visibility:
            visibility = metar.visibility.statute_miles or 10.0

        # Extract sky conditions
        sky_conditions = []
        ceiling_ft = None
        for layer in metar.clouds:
            coverage = layer.coverage.value if hasattr(layer.coverage, 'value') else str(layer.coverage)
            sky_conditions.append(f"{coverage} {layer.base_ft_agl}")
            if layer.coverage.name in ('BKN', 'OVC', 'VV') and ceiling_ft is None:
                ceiling_ft = layer.base_ft_agl

        # Extract weather phenomena
        weather_phenomena = []
        for wx in metar.weather:
            wx_str = ""
            if hasattr(wx, 'intensity') and wx.intensity:
                wx_str += wx.intensity.value
            if hasattr(wx, 'phenomena'):
                for p in wx.phenomena:
                    wx_str += p.value if hasattr(p, 'value') else str(p)
            if wx_str:
                weather_phenomena.append(wx_str)

        # Create new ATIS
        atis = ATISInformation(
            airport_icao=self._airport_icao,
            information_letter=self.current_letter,
            issue_time=datetime.now(timezone.utc),
            observation_time=metar.observation_time,
            wind_direction=wind_dir,
            wind_speed=wind_speed,
            wind_gust=wind_gust,
            wind_variable_from=wind_var_from,
            wind_variable_to=wind_var_to,
            visibility_sm=visibility,
            weather_phenomena=weather_phenomena,
            ceiling_ft=ceiling_ft,
            sky_conditions=sky_conditions,
            temperature_c=metar.temperature_c,
            dewpoint_c=metar.dewpoint_c,
            altimeter_inhg=metar.altimeter_inhg,
            configuration=config,
            notams=notams or [],
            remarks=remarks or [],
        )

        self._current_atis = atis
        self._last_metar = metar
        self._last_configuration = config
        self._last_update_time = datetime.now(timezone.utc)
        self._update_count += 1

        # Notify callbacks
        for callback in self._on_atis_update:
            try:
                callback(atis)
            except Exception as e:
                logger.error(f"Error in ATIS update callback: {e}")

        logger.info(
            f"ATIS {self._airport_icao} updated to Information {self.current_phonetic}"
        )

        return atis

    def update_configuration(
        self,
        configuration: RunwayConfiguration,
    ) -> Optional[ATISInformation]:
        """
        Update runway configuration, triggering ATIS update if changed.

        Args:
            configuration: New runway configuration

        Returns:
            Updated ATISInformation or None if no change
        """
        if configuration == self._last_configuration:
            return None

        if self._last_metar:
            return self.update_from_metar(
                self._last_metar,
                configuration=configuration,
            )

        # No METAR yet, just store configuration
        self._last_configuration = configuration
        return None

    def force_update(self) -> Optional[ATISInformation]:
        """
        Force an ATIS update with new letter.

        Returns:
            New ATISInformation or None if no data available
        """
        if not self._last_metar:
            return None

        self._increment_letter()
        return self.update_from_metar(
            self._last_metar,
            configuration=self._last_configuration,
        )

    def check_update_needed(self, current_time: datetime) -> bool:
        """
        Check if automatic update is needed based on time interval.

        Args:
            current_time: Current time

        Returns:
            True if update needed
        """
        if not self._last_update_time:
            return True

        elapsed = (current_time - self._last_update_time).total_seconds()
        return elapsed >= self._auto_update_interval

    def verify_pilot_atis(self, pilot_letter: str) -> bool:
        """
        Verify a pilot has current ATIS.

        Args:
            pilot_letter: The ATIS letter the pilot reported

        Returns:
            True if pilot has current information
        """
        if not self._current_atis:
            return False

        return pilot_letter.upper() == self.current_letter

    def _increment_letter(self) -> None:
        """Increment to next ATIS letter (wraps from Z to A)."""
        self._letter_index = (self._letter_index + 1) % 26

    def _has_significant_weather_change(self, new_metar: "METAR") -> bool:
        """
        Determine if weather change is significant enough for ATIS update.

        Significant changes include:
        - Wind direction change > 30 degrees
        - Wind speed change > 5 knots
        - Visibility change category
        - Ceiling change category
        - New weather phenomena
        """
        if not self._last_metar:
            return True

        old = self._last_metar
        new = new_metar

        # Wind direction change
        if old.wind and new.wind:
            if old.wind.direction_degrees and new.wind.direction_degrees:
                dir_diff = abs(old.wind.direction_degrees - new.wind.direction_degrees)
                dir_diff = min(dir_diff, 360 - dir_diff)  # Handle wraparound
                if dir_diff > 30:
                    return True

            # Wind speed change
            if old.wind.speed_knots and new.wind.speed_knots:
                if abs(old.wind.speed_knots - new.wind.speed_knots) > 5:
                    return True

        # Visibility category change
        old_vis = old.visibility.statute_miles if old.visibility else 10
        new_vis = new.visibility.statute_miles if new.visibility else 10

        def vis_category(v: float) -> int:
            if v < 1:
                return 0
            if v < 3:
                return 1
            if v < 5:
                return 2
            return 3

        if vis_category(old_vis) != vis_category(new_vis):
            return True

        # Flight category change
        if old.flight_category != new.flight_category:
            return True

        # Altimeter change > 0.05 inHg
        if old.altimeter_inhg and new.altimeter_inhg:
            if abs(old.altimeter_inhg - new.altimeter_inhg) > 0.05:
                return True

        return False

    def get_statistics(self) -> dict[str, Any]:
        """Get ATIS manager statistics."""
        return {
            "airport": self._airport_icao,
            "current_letter": self.current_letter,
            "current_phonetic": self.current_phonetic,
            "update_count": self._update_count,
            "weather_updates": self._weather_updates,
            "config_updates": self._config_updates,
            "last_update": self._last_update_time.isoformat() if self._last_update_time else None,
        }

    def __repr__(self) -> str:
        return f"ATISManager({self._airport_icao}, Info {self.current_letter})"


def create_atis_from_manual(
    airport_icao: str,
    letter: str,
    wind_direction: int,
    wind_speed: int,
    visibility_sm: float,
    ceiling_ft: Optional[int],
    temperature_c: float,
    dewpoint_c: float,
    altimeter_inhg: float,
    arrival_runways: list[str],
    departure_runways: list[str],
    approaches: Optional[dict[str, ApproachType]] = None,
    notams: Optional[list[str]] = None,
    remarks: Optional[list[str]] = None,
) -> ATISInformation:
    """
    Create ATIS information manually (for testing or scenarios).

    Args:
        airport_icao: ICAO airport code
        letter: ATIS letter (A-Z)
        wind_direction: Wind direction in degrees
        wind_speed: Wind speed in knots
        visibility_sm: Visibility in statute miles
        ceiling_ft: Ceiling in feet (or None for unlimited)
        temperature_c: Temperature in Celsius
        dewpoint_c: Dewpoint in Celsius
        altimeter_inhg: Altimeter setting in inches Hg
        arrival_runways: List of arrival runway identifiers
        departure_runways: List of departure runway identifiers
        approaches: Dict mapping runway to approach type
        notams: List of NOTAM strings
        remarks: List of remarks

    Returns:
        ATISInformation instance
    """
    config = RunwayConfiguration(
        arrival_runways=arrival_runways,
        departure_runways=departure_runways,
        approaches_in_use=approaches or {},
    )

    return ATISInformation(
        airport_icao=airport_icao,
        information_letter=letter.upper(),
        issue_time=datetime.now(timezone.utc),
        observation_time=datetime.now(timezone.utc),
        wind_direction=wind_direction,
        wind_speed=wind_speed,
        visibility_sm=visibility_sm,
        ceiling_ft=ceiling_ft,
        temperature_c=temperature_c,
        dewpoint_c=dewpoint_c,
        altimeter_inhg=altimeter_inhg,
        configuration=config,
        notams=notams or [],
        remarks=remarks or [],
    )


# =============================================================================
# D-ATIS FUNCTIONALITY (FAA 7110.65 2-9-6)
# =============================================================================


@dataclass
class DATISInfo:
    """
    Digital ATIS (D-ATIS) information per FAA 7110.65 2-9-6.

    D-ATIS provides ATIS information via datalink, reducing radio congestion.
    Aircraft with ACARS/FANS capability can receive D-ATIS automatically.
    """

    airport_icao: str = ""
    information_letter: str = ""
    text_content: str = ""

    # D-ATIS specific
    d_atis_code: str = ""  # Unique identifier for this D-ATIS
    acars_address: str = ""  # ACARS uplink address
    telephone_number: str = ""  # Telephone access number

    # Availability
    is_available: bool = True
    last_updated: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Metadata
    frequency_mhz: Optional[float] = None  # Voice ATIS frequency for backup
    service_provider: str = ""  # D-ATIS service provider


def create_d_atis(
    atis_info: "ATISInformation",
    acars_address: str = "",
    telephone_number: str = "",
) -> DATISInfo:
    """
    Create D-ATIS from voice ATIS per FAA 7110.65 2-9-6.

    Args:
        atis_info: Source ATISInformation
        acars_address: ACARS uplink address
        telephone_number: Telephone access number

    Returns:
        DATISInfo for datalink transmission
    """
    # Generate text content (abbreviated for datalink)
    text_parts = [
        f"{atis_info.airport_icao} ATIS {atis_info.information_letter}",
        f"WND {atis_info.wind_direction:03d}/{atis_info.wind_speed:02d}",
        f"VIS {atis_info.visibility_sm:.1f}SM",
    ]

    if atis_info.ceiling_ft:
        text_parts.append(f"CIG {atis_info.ceiling_ft}")

    text_parts.extend([
        f"TMP {atis_info.temperature_c:.0f}/{atis_info.dewpoint_c:.0f}",
        f"ALT {atis_info.altimeter_inhg:.2f}",
    ])

    if atis_info.configuration.arrival_runways:
        text_parts.append(f"ARR RWY {','.join(atis_info.configuration.arrival_runways)}")
    if atis_info.configuration.departure_runways:
        text_parts.append(f"DEP RWY {','.join(atis_info.configuration.departure_runways)}")

    return DATISInfo(
        airport_icao=atis_info.airport_icao,
        information_letter=atis_info.information_letter,
        text_content=" ".join(text_parts),
        d_atis_code=f"{atis_info.airport_icao}{atis_info.information_letter}",
        acars_address=acars_address,
        telephone_number=telephone_number,
    )


# =============================================================================
# NOTAM PRIORITY SORTING (FAA 7110.65 2-9-4)
# =============================================================================


class NOTAMPriority(Enum):
    """NOTAM priority levels for ATIS inclusion."""

    CRITICAL = 1  # Runway closures, ILS OTS, safety-critical
    HIGH = 2  # Taxiway closures, lighting issues
    MEDIUM = 3  # Construction, temporary restrictions
    LOW = 4  # Informational, long-term notices


@dataclass
class PrioritizedNOTAM:
    """NOTAM with priority for ATIS sorting."""

    notam_id: str = ""
    text: str = ""
    priority: NOTAMPriority = NOTAMPriority.MEDIUM
    is_safety_critical: bool = False
    expires_at: Optional[datetime] = None


def prioritize_notams(
    notams: list[str],
    max_notams: int = 10,
) -> list[PrioritizedNOTAM]:
    """
    Prioritize NOTAMs for ATIS inclusion per FAA 7110.65 2-9-4.

    Priority order:
    1. Runway/taxiway closures
    2. Navigation aid outages
    3. Lighting system issues
    4. Other operational impacts
    5. Informational notices

    Args:
        notams: List of NOTAM text strings
        max_notams: Maximum NOTAMs to include

    Returns:
        Sorted list of PrioritizedNOTAMs
    """
    prioritized = []

    for i, notam_text in enumerate(notams):
        notam = PrioritizedNOTAM(
            notam_id=f"N{i+1:04d}",
            text=notam_text,
        )

        text_upper = notam_text.upper()

        # Critical priority - runway/ILS closures
        if any(kw in text_upper for kw in ["RWY CLSD", "RUNWAY CLOSED", "ILS OTS", "GS OTS"]):
            notam.priority = NOTAMPriority.CRITICAL
            notam.is_safety_critical = True

        # High priority - taxiway closures, lighting
        elif any(kw in text_upper for kw in ["TWY CLSD", "TAXIWAY CLOSED", "LGTS OTS", "RWY LGTS"]):
            notam.priority = NOTAMPriority.HIGH

        # Medium priority - VOR/NDB issues, construction
        elif any(kw in text_upper for kw in ["VOR OTS", "NDB OTS", "CONST", "CONSTRUCTION"]):
            notam.priority = NOTAMPriority.MEDIUM

        # Low priority - informational
        else:
            notam.priority = NOTAMPriority.LOW

        prioritized.append(notam)

    # Sort by priority (lower number = higher priority)
    prioritized.sort(key=lambda n: n.priority.value)

    # Return top max_notams
    return prioritized[:max_notams]


def format_notams_for_atis(
    prioritized_notams: list[PrioritizedNOTAM],
) -> list[str]:
    """
    Format prioritized NOTAMs for ATIS broadcast.

    Args:
        prioritized_notams: Sorted list of prioritized NOTAMs

    Returns:
        List of formatted NOTAM strings for ATIS
    """
    return [n.text for n in prioritized_notams]


# =============================================================================
# APPROACH MINIMUMS (FAA 7110.65 5-4-18)
# =============================================================================


@dataclass
class ApproachMinimums:
    """
    Approach minimums per FAA 7110.65 5-4-18.

    Each approach type has specific ceiling and visibility requirements.
    """

    approach_type: "ApproachType"
    runway: str = ""

    # Decision altitude/height (for precision approaches)
    decision_altitude_ft: Optional[int] = None  # DA/DH in feet MSL/AGL

    # Minimum descent altitude (for non-precision approaches)
    minimum_descent_altitude_ft: Optional[int] = None  # MDA in feet MSL

    # Visibility requirements
    visibility_sm: float = 0.5  # Statute miles
    rvr_ft: Optional[int] = None  # Runway Visual Range in feet

    # Category (I, II, III)
    category: str = "I"

    # HAT (Height Above Touchdown)
    hat_ft: Optional[int] = None


# Standard approach minimums by type
STANDARD_APPROACH_MINIMUMS = {
    "ILS_CAT_I": ApproachMinimums(
        approach_type=ApproachType.ILS,
        decision_altitude_ft=200,
        visibility_sm=0.5,
        rvr_ft=2400,
        category="I",
        hat_ft=200,
    ),
    "ILS_CAT_II": ApproachMinimums(
        approach_type=ApproachType.ILS,
        decision_altitude_ft=100,
        visibility_sm=0.25,
        rvr_ft=1200,
        category="II",
        hat_ft=100,
    ),
    "ILS_CAT_IIIA": ApproachMinimums(
        approach_type=ApproachType.ILS,
        decision_altitude_ft=0,
        visibility_sm=0.0,
        rvr_ft=700,
        category="IIIA",
        hat_ft=0,
    ),
    "ILS_CAT_IIIB": ApproachMinimums(
        approach_type=ApproachType.ILS,
        decision_altitude_ft=0,
        visibility_sm=0.0,
        rvr_ft=150,
        category="IIIB",
        hat_ft=0,
    ),
    "LOC": ApproachMinimums(
        approach_type=ApproachType.LOC,
        minimum_descent_altitude_ft=500,
        visibility_sm=1.0,
        rvr_ft=5000,
    ),
    "VOR": ApproachMinimums(
        approach_type=ApproachType.VOR,
        minimum_descent_altitude_ft=600,
        visibility_sm=1.0,
    ),
    "RNAV_GPS_LPV": ApproachMinimums(
        approach_type=ApproachType.RNAV,
        decision_altitude_ft=200,
        visibility_sm=0.5,
        rvr_ft=2400,
    ),
    "RNAV_GPS_LNAV_VNAV": ApproachMinimums(
        approach_type=ApproachType.RNAV,
        decision_altitude_ft=250,
        visibility_sm=0.75,
    ),
    "RNAV_GPS_LNAV": ApproachMinimums(
        approach_type=ApproachType.RNAV,
        minimum_descent_altitude_ft=400,
        visibility_sm=1.0,
    ),
    "VISUAL": ApproachMinimums(
        approach_type=ApproachType.VISUAL,
        minimum_descent_altitude_ft=0,
        visibility_sm=3.0,  # Must have runway in sight
    ),
}


def check_approach_minimums(
    approach_type: str,
    ceiling_ft: int,
    visibility_sm: float,
    rvr_ft: Optional[int] = None,
) -> tuple[bool, Optional[str]]:
    """
    Check if weather meets approach minimums per FAA 7110.65 5-4-18.

    Args:
        approach_type: Type of approach (e.g., "ILS_CAT_I", "VOR")
        ceiling_ft: Reported ceiling in feet
        visibility_sm: Reported visibility in statute miles
        rvr_ft: Runway visual range in feet (if available)

    Returns:
        Tuple of (meets_minimums, reason_if_not)
    """
    minimums = STANDARD_APPROACH_MINIMUMS.get(approach_type)
    if not minimums:
        return True, None  # Unknown approach type, allow

    # Check ceiling against DA/MDA
    required_ceiling = (
        minimums.decision_altitude_ft or
        minimums.minimum_descent_altitude_ft or
        0
    )
    if ceiling_ft < required_ceiling:
        return False, (
            f"Ceiling {ceiling_ft}ft below {approach_type} minimum "
            f"{required_ceiling}ft"
        )

    # Check visibility
    # RVR takes precedence if available
    if rvr_ft is not None and minimums.rvr_ft is not None:
        if rvr_ft < minimums.rvr_ft:
            return False, (
                f"RVR {rvr_ft}ft below {approach_type} minimum "
                f"{minimums.rvr_ft}ft"
            )
    elif visibility_sm < minimums.visibility_sm:
        return False, (
            f"Visibility {visibility_sm}SM below {approach_type} minimum "
            f"{minimums.visibility_sm}SM"
        )

    return True, None


def get_available_approaches(
    ceiling_ft: int,
    visibility_sm: float,
    rvr_ft: Optional[int] = None,
) -> list[str]:
    """
    Get list of approaches available given current weather.

    Args:
        ceiling_ft: Current ceiling in feet
        visibility_sm: Current visibility in statute miles
        rvr_ft: Current RVR in feet (if available)

    Returns:
        List of available approach types
    """
    available = []

    for approach_type in STANDARD_APPROACH_MINIMUMS:
        meets, _ = check_approach_minimums(
            approach_type, ceiling_ft, visibility_sm, rvr_ft
        )
        if meets:
            available.append(approach_type)

    return available


# =============================================================================
# WEATHER/ATIS ENHANCEMENTS (FAA 7110.65 3-2-1)
# =============================================================================


class WeatherAlertLevel(Enum):
    """Weather alert levels per FAA 7110.65 3-2-1."""

    NORMAL = auto()  # Standard weather conditions
    ADVISORY = auto()  # Weather advisory - increased awareness
    WARNING = auto()  # Weather warning - significant impact
    CRITICAL = auto()  # Critical weather - major operational impact


class WeatherPhenomenon(Enum):
    """Weather phenomena requiring specific ATIS/controller action per 7110.65."""

    WIND_SHEAR = auto()  # 3-1-8b - Wind shear advisories
    MICROBURST = auto()  # 3-1-8b - Microburst alerts
    THUNDERSTORM = auto()  # 3-2-1 - Convective weather
    BRAKING_ACTION = auto()  # 3-3-5 - Runway braking reports
    LOW_LEVEL_WINDSHEAR_ALERT = auto()  # LLWAS alert
    VOLCANIC_ASH = auto()  # Volcanic ash advisory
    TURBULENCE = auto()  # PIREPs of turbulence
    ICING = auto()  # PIREPs of icing
    LOW_VISIBILITY = auto()  # Low visibility procedures
    RVR_ROLLOUT = auto()  # RVR touchdown/mid/rollout


@dataclass
class WeatherAlert:
    """Weather alert per FAA 7110.65 3-2-1."""

    phenomenon: WeatherPhenomenon
    level: WeatherAlertLevel
    description: str
    issued_at: datetime
    expires_at: Optional[datetime] = None

    # Location specifics
    runway: Optional[str] = None
    altitude_ft: Optional[int] = None
    direction: Optional[str] = None

    # Source
    source: str = ""  # LLWAS, PIREP, METAR, etc.

    # For braking action
    braking_action: Optional[str] = None  # GOOD, MEDIUM, POOR, NIL

    def is_active(self, current_time: Optional[datetime] = None) -> bool:
        """Check if alert is still active."""
        now = current_time or datetime.now(timezone.utc)
        if self.expires_at and now > self.expires_at:
            return False
        return True


@dataclass
class ATISWeatherEnhancer:
    """
    Enhances ATIS with weather information per FAA 7110.65 3-2-1.

    Per 7110.65:
    - 3-2-1: Controllers must include current weather in ATIS
    - 3-1-8b: Wind shear and microburst alerts must be broadcast
    - 3-3-5: Braking action reports must be included when available

    This class adds enhanced weather tracking and alert management.
    """

    airport_icao: str = ""

    # Active alerts
    active_alerts: list[WeatherAlert] = field(default_factory=list)

    # Weather history for trend analysis
    weather_history: list[dict] = field(default_factory=list)

    # Braking action reports by runway
    braking_reports: dict[str, str] = field(default_factory=dict)

    # PIREPs in area
    pireps: list[dict] = field(default_factory=list)

    # Callbacks
    on_weather_alert: Optional[Any] = None
    on_atis_update_required: Optional[Any] = None

    def add_weather_alert(
        self,
        phenomenon: WeatherPhenomenon,
        description: str,
        level: WeatherAlertLevel = WeatherAlertLevel.WARNING,
        runway: Optional[str] = None,
        source: str = "ATCT",
        expires_in_minutes: Optional[int] = None,
    ) -> WeatherAlert:
        """
        Add a weather alert per FAA 7110.65.

        Args:
            phenomenon: Type of weather phenomenon
            description: Description of the alert
            level: Alert level
            runway: Affected runway (if applicable)
            source: Source of the alert
            expires_in_minutes: Minutes until alert expires

        Returns:
            Created WeatherAlert
        """
        now = datetime.now(timezone.utc)
        expires = None
        if expires_in_minutes:
            from datetime import timedelta
            expires = now + timedelta(minutes=expires_in_minutes)

        alert = WeatherAlert(
            phenomenon=phenomenon,
            level=level,
            description=description,
            issued_at=now,
            expires_at=expires,
            runway=runway,
            source=source,
        )

        self.active_alerts.append(alert)

        logger.info(
            f"7110.65 3-2-1: Weather alert issued for {self.airport_icao}: "
            f"{phenomenon.name} - {description}"
        )

        if self.on_weather_alert:
            self.on_weather_alert(alert)

        # Trigger ATIS update requirement
        if self.on_atis_update_required:
            self.on_atis_update_required()

        return alert

    def add_wind_shear_alert(
        self,
        runway: str,
        gain_or_loss: str,
        knots: int,
        phase: str = "DEPARTURE",
    ) -> WeatherAlert:
        """
        Add wind shear alert per FAA 7110.65 3-1-8b.

        Per 3-1-8b, wind shear alerts must be issued to pilots
        and included in ATIS.

        Args:
            runway: Affected runway
            gain_or_loss: "GAIN" or "LOSS"
            knots: Magnitude in knots
            phase: "DEPARTURE" or "APPROACH"

        Returns:
            Created WeatherAlert
        """
        description = f"{gain_or_loss} {knots}KT {phase} RWY{runway}"

        return self.add_weather_alert(
            phenomenon=WeatherPhenomenon.WIND_SHEAR,
            description=description,
            level=WeatherAlertLevel.WARNING,
            runway=runway,
            source="LLWAS",
            expires_in_minutes=15,
        )

    def add_microburst_alert(
        self,
        runway: str,
        wind_change_kts: int,
    ) -> WeatherAlert:
        """
        Add microburst alert per FAA 7110.65 3-1-8b.

        Microbursts are CRITICAL and require immediate broadcast.

        Args:
            runway: Affected runway
            wind_change_kts: Magnitude of wind change in knots

        Returns:
            Created WeatherAlert
        """
        description = f"MICROBURST ALERT RWY{runway}, {wind_change_kts}KT LOSS"

        return self.add_weather_alert(
            phenomenon=WeatherPhenomenon.MICROBURST,
            description=description,
            level=WeatherAlertLevel.CRITICAL,
            runway=runway,
            source="TDWR",
            expires_in_minutes=5,
        )

    def update_braking_action(
        self,
        runway: str,
        braking_action: str,
        source: str = "PIREP",
    ) -> WeatherAlert:
        """
        Update braking action report per FAA 7110.65 3-3-5.

        Per 3-3-5, braking action reports from pilots
        must be passed to other pilots and included in ATIS.

        Args:
            runway: Runway identifier
            braking_action: GOOD, MEDIUM, POOR, or NIL
            source: Source of the report

        Returns:
            Created WeatherAlert
        """
        self.braking_reports[runway] = braking_action

        description = f"BRAKING ACTION {braking_action} RWY{runway}"

        level = WeatherAlertLevel.NORMAL
        if braking_action in ("POOR", "NIL"):
            level = WeatherAlertLevel.WARNING
        elif braking_action == "MEDIUM":
            level = WeatherAlertLevel.ADVISORY

        alert = self.add_weather_alert(
            phenomenon=WeatherPhenomenon.BRAKING_ACTION,
            description=description,
            level=level,
            runway=runway,
            source=source,
            expires_in_minutes=60,
        )

        alert.braking_action = braking_action
        return alert

    def get_active_alerts(
        self,
        runway: Optional[str] = None,
        min_level: WeatherAlertLevel = WeatherAlertLevel.NORMAL,
    ) -> list[WeatherAlert]:
        """
        Get active weather alerts.

        Args:
            runway: Filter by runway (None for all)
            min_level: Minimum alert level to include

        Returns:
            List of active alerts
        """
        now = datetime.now(timezone.utc)

        alerts = [
            a for a in self.active_alerts
            if a.is_active(now)
            and a.level.value >= min_level.value
        ]

        if runway:
            alerts = [a for a in alerts if a.runway == runway or a.runway is None]

        return alerts

    def get_atis_weather_text(self) -> str:
        """
        Generate weather alert text for ATIS per 7110.65 3-2-1.

        Returns:
            Text to include in ATIS broadcast
        """
        alerts = self.get_active_alerts(min_level=WeatherAlertLevel.ADVISORY)

        if not alerts:
            return ""

        parts = []

        # Critical alerts first
        critical = [a for a in alerts if a.level == WeatherAlertLevel.CRITICAL]
        for alert in critical:
            parts.append(f"ATTENTION ALL AIRCRAFT: {alert.description}")

        # Wind shear alerts
        wind_shear = [a for a in alerts if a.phenomenon == WeatherPhenomenon.WIND_SHEAR]
        for alert in wind_shear:
            parts.append(f"WIND SHEAR ALERT: {alert.description}")

        # Braking action
        braking = [a for a in alerts if a.phenomenon == WeatherPhenomenon.BRAKING_ACTION]
        for alert in braking:
            parts.append(f"BRAKING ACTION: {alert.description}")

        # Other advisories
        others = [
            a for a in alerts
            if a.phenomenon not in (
                WeatherPhenomenon.WIND_SHEAR,
                WeatherPhenomenon.BRAKING_ACTION,
                WeatherPhenomenon.MICROBURST,
            )
            and a.level != WeatherAlertLevel.CRITICAL
        ]
        for alert in others:
            parts.append(alert.description)

        return ", ".join(parts)

    def cleanup_expired_alerts(self) -> int:
        """
        Remove expired alerts.

        Returns:
            Number of alerts removed
        """
        now = datetime.now(timezone.utc)
        original_count = len(self.active_alerts)

        self.active_alerts = [
            a for a in self.active_alerts
            if a.is_active(now)
        ]

        removed = original_count - len(self.active_alerts)
        if removed > 0:
            logger.debug(f"Cleaned up {removed} expired weather alerts")

        return removed

    def get_statistics(self) -> dict:
        """Get weather alert statistics."""
        self.cleanup_expired_alerts()

        alert_counts = {}
        for alert in self.active_alerts:
            phen = alert.phenomenon.name
            alert_counts[phen] = alert_counts.get(phen, 0) + 1

        return {
            "airport": self.airport_icao,
            "active_alerts": len(self.active_alerts),
            "alert_counts_by_phenomenon": alert_counts,
            "braking_reports": dict(self.braking_reports),
            "pireps_count": len(self.pireps),
        }
