"""
Weather data schemas and models.

Defines data structures for aviation weather products including
METAR, TAF, PIREPs, SIGMETs, and AIRMETs.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Optional
from uuid import uuid4


logger = logging.getLogger(__name__)


class FlightCategory(Enum):
    """Flight category based on ceiling and visibility."""

    VFR = auto()  # Ceiling > 3000 ft AGL AND visibility > 5 SM
    MVFR = auto()  # Ceiling 1000-3000 ft OR visibility 3-5 SM
    IFR = auto()  # Ceiling 500-1000 ft OR visibility 1-3 SM
    LIFR = auto()  # Ceiling < 500 ft OR visibility < 1 SM


class CloudType(Enum):
    """Cloud cover type."""

    SKC = "SKC"  # Sky clear
    CLR = "CLR"  # Clear below 12,000 ft
    FEW = "FEW"  # Few (1/8 - 2/8)
    SCT = "SCT"  # Scattered (3/8 - 4/8)
    BKN = "BKN"  # Broken (5/8 - 7/8)
    OVC = "OVC"  # Overcast (8/8)
    VV = "VV"  # Vertical visibility (obscured)


class WeatherPhenomenon(Enum):
    """Significant weather phenomena."""

    # Precipitation
    RA = "RA"  # Rain
    SN = "SN"  # Snow
    DZ = "DZ"  # Drizzle
    SG = "SG"  # Snow grains
    IC = "IC"  # Ice crystals
    PL = "PL"  # Ice pellets
    GR = "GR"  # Hail
    GS = "GS"  # Small hail
    UP = "UP"  # Unknown precipitation

    # Obscuration
    FG = "FG"  # Fog
    BR = "BR"  # Mist
    HZ = "HZ"  # Haze
    FU = "FU"  # Smoke
    SA = "SA"  # Sand
    DU = "DU"  # Dust
    VA = "VA"  # Volcanic ash

    # Other
    SQ = "SQ"  # Squall
    FC = "FC"  # Funnel cloud/tornado
    TS = "TS"  # Thunderstorm
    SS = "SS"  # Sandstorm
    DS = "DS"  # Duststorm
    PO = "PO"  # Dust/sand whirls
    SH = "SH"  # Showers


class WeatherIntensity(Enum):
    """Weather intensity modifier."""

    LIGHT = "-"
    MODERATE = ""
    HEAVY = "+"
    VICINITY = "VC"


class TurbulenceIntensity(Enum):
    """Turbulence intensity levels."""

    NONE = auto()
    LIGHT = auto()  # Light turbulence
    LIGHT_MODERATE = auto()  # Light to moderate
    MODERATE = auto()  # Moderate turbulence
    MODERATE_SEVERE = auto()  # Moderate to severe
    SEVERE = auto()  # Severe turbulence
    EXTREME = auto()  # Extreme turbulence


class IcingIntensity(Enum):
    """Icing intensity levels."""

    NONE = auto()
    TRACE = auto()  # Trace icing
    LIGHT = auto()  # Light icing
    MODERATE = auto()  # Moderate icing
    SEVERE = auto()  # Severe icing


class IcingType(Enum):
    """Type of aircraft icing."""

    RIME = auto()  # Rime ice
    CLEAR = auto()  # Clear ice
    MIXED = auto()  # Mixed rime and clear


class SigmetType(Enum):
    """Type of SIGMET/AIRMET."""

    CONVECTIVE = auto()  # Convective SIGMET
    NON_CONVECTIVE = auto()  # Non-convective SIGMET
    AIRMET_SIERRA = auto()  # IFR conditions
    AIRMET_TANGO = auto()  # Turbulence
    AIRMET_ZULU = auto()  # Icing


@dataclass
class CloudLayer:
    """A single cloud layer."""

    coverage: CloudType
    base_ft_agl: int  # Base altitude in feet AGL
    cloud_type: Optional[str] = None  # CB, TCU, etc.

    def __str__(self) -> str:
        result = f"{self.coverage.value}{self.base_ft_agl:03d}"
        if self.cloud_type:
            result += self.cloud_type
        return result


@dataclass
class WeatherCondition:
    """A weather condition (precipitation, obscuration, etc.)."""

    phenomena: list[WeatherPhenomenon]
    intensity: WeatherIntensity = WeatherIntensity.MODERATE
    descriptor: Optional[str] = None  # MI, PR, BC, DR, BL, FZ, etc.

    def __str__(self) -> str:
        result = self.intensity.value
        if self.descriptor:
            result += self.descriptor
        result += "".join(p.value for p in self.phenomena)
        return result


@dataclass
class Wind:
    """Wind observation or forecast."""

    direction_degrees: Optional[int]  # None = variable
    speed_kt: int
    gust_kt: Optional[int] = None
    variable_from: Optional[int] = None
    variable_to: Optional[int] = None

    @property
    def is_variable(self) -> bool:
        return self.direction_degrees is None

    @property
    def is_gusty(self) -> bool:
        return self.gust_kt is not None and self.gust_kt > self.speed_kt

    def __str__(self) -> str:
        if self.is_variable:
            result = f"VRB{self.speed_kt:02d}KT"
        else:
            result = f"{self.direction_degrees:03d}{self.speed_kt:02d}"
            if self.gust_kt:
                result += f"G{self.gust_kt:02d}"
            result += "KT"
        return result


@dataclass
class Visibility:
    """Visibility observation."""

    statute_miles: float
    is_variable: bool = False
    variable_min: Optional[float] = None
    variable_max: Optional[float] = None

    def __str__(self) -> str:
        if self.statute_miles >= 10:
            return "10SM"
        elif self.statute_miles >= 1:
            return f"{int(self.statute_miles)}SM"
        else:
            # Convert to fractions
            fractions = {
                0.25: "1/4SM",
                0.5: "1/2SM",
                0.75: "3/4SM",
            }
            return fractions.get(self.statute_miles, f"{self.statute_miles}SM")


@dataclass
class METAR:
    """
    METAR (Meteorological Aerodrome Report).

    Current weather observation at an airport.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Station info
    station_id: str = ""  # ICAO code (e.g., "KJFK")
    observation_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    is_auto: bool = False  # Automated observation
    is_corrected: bool = False  # Corrected report
    is_speci: bool = False  # Special report

    # Wind
    wind: Optional[Wind] = None

    # Visibility
    visibility: Optional[Visibility] = None

    # Weather
    weather: list[WeatherCondition] = field(default_factory=list)

    # Clouds
    clouds: list[CloudLayer] = field(default_factory=list)

    # Temperature/Dewpoint
    temperature_c: Optional[float] = None
    dewpoint_c: Optional[float] = None

    # Altimeter
    altimeter_inhg: Optional[float] = None

    # Remarks
    remarks: str = ""

    # Raw METAR string
    raw_text: str = ""

    # Computed fields
    flight_category: FlightCategory = FlightCategory.VFR

    # Cache time
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self):
        """Compute derived fields after initialization."""
        self.flight_category = self._compute_flight_category()

    def _compute_flight_category(self) -> FlightCategory:
        """Determine flight category from ceiling and visibility."""
        # Find ceiling (lowest BKN or OVC layer)
        ceiling_ft = None
        for layer in self.clouds:
            if layer.coverage in (CloudType.BKN, CloudType.OVC, CloudType.VV):
                ceiling_ft = layer.base_ft_agl
                break

        vis_sm = self.visibility.statute_miles if self.visibility else 10.0

        # LIFR: Ceiling < 500 ft OR visibility < 1 SM
        if (ceiling_ft is not None and ceiling_ft < 500) or vis_sm < 1:
            return FlightCategory.LIFR

        # IFR: Ceiling 500-999 ft OR visibility 1-3 SM
        if (ceiling_ft is not None and ceiling_ft < 1000) or vis_sm < 3:
            return FlightCategory.IFR

        # MVFR: Ceiling 1000-3000 ft OR visibility 3-5 SM
        if (ceiling_ft is not None and ceiling_ft <= 3000) or vis_sm <= 5:
            return FlightCategory.MVFR

        # VFR: Ceiling > 3000 ft AND visibility > 5 SM
        return FlightCategory.VFR

    @property
    def ceiling_ft(self) -> Optional[int]:
        """Get ceiling height in feet AGL."""
        for layer in self.clouds:
            if layer.coverage in (CloudType.BKN, CloudType.OVC, CloudType.VV):
                return layer.base_ft_agl
        return None

    @property
    def is_vfr(self) -> bool:
        return self.flight_category == FlightCategory.VFR

    @property
    def is_ifr(self) -> bool:
        return self.flight_category in (FlightCategory.IFR, FlightCategory.LIFR)

    @property
    def density_altitude_ft(self) -> Optional[float]:
        """Estimate density altitude (simplified)."""
        if self.temperature_c is None or self.altimeter_inhg is None:
            return None

        # Pressure altitude (assuming field elevation ~0)
        pressure_alt = (29.92 - self.altimeter_inhg) * 1000

        # Standard temp at sea level is 15C
        isa_deviation = self.temperature_c - 15

        # Density altitude = pressure altitude + (120 * ISA deviation)
        return pressure_alt + (120 * isa_deviation)

    def age_minutes(self) -> float:
        """Get age of observation in minutes."""
        now = datetime.now(timezone.utc)
        delta = now - self.observation_time
        return delta.total_seconds() / 60


@dataclass
class TAFPeriod:
    """A single forecast period within a TAF."""

    start_time: datetime
    end_time: datetime

    # Change indicator
    change_type: str = "FM"  # FM, TEMPO, BECMG, PROB30, PROB40

    # Forecast conditions
    wind: Optional[Wind] = None
    visibility: Optional[Visibility] = None
    weather: list[WeatherCondition] = field(default_factory=list)
    clouds: list[CloudLayer] = field(default_factory=list)

    # Wind shear
    wind_shear_height_ft: Optional[int] = None
    wind_shear_direction: Optional[int] = None
    wind_shear_speed_kt: Optional[int] = None


@dataclass
class TAF:
    """
    TAF (Terminal Aerodrome Forecast).

    Aviation weather forecast for an airport.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Station info
    station_id: str = ""  # ICAO code
    issue_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    valid_from: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    valid_to: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Is this an amendment?
    is_amended: bool = False
    is_corrected: bool = False

    # Forecast periods
    periods: list[TAFPeriod] = field(default_factory=list)

    # Raw TAF string
    raw_text: str = ""

    # Cache time
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def get_forecast_at(self, time: datetime) -> Optional[TAFPeriod]:
        """Get the applicable forecast period for a given time."""
        if time < self.valid_from or time > self.valid_to:
            return None

        # Find the most recent applicable period
        applicable = None
        for period in self.periods:
            if period.start_time <= time:
                if period.change_type in ("FM", "BECMG"):
                    applicable = period
                elif period.change_type.startswith("TEMPO") or period.change_type.startswith("PROB"):
                    # TEMPO/PROB periods overlay the base period
                    if period.end_time >= time:
                        # Return the TEMPO/PROB if currently active
                        return period

        return applicable

    def get_worst_category(self) -> FlightCategory:
        """Get the worst flight category in the TAF."""
        worst = FlightCategory.VFR

        for period in self.periods:
            # Calculate category for this period
            ceiling_ft = None
            for layer in period.clouds:
                if layer.coverage in (CloudType.BKN, CloudType.OVC, CloudType.VV):
                    ceiling_ft = layer.base_ft_agl
                    break

            vis_sm = period.visibility.statute_miles if period.visibility else 10.0

            if (ceiling_ft is not None and ceiling_ft < 500) or vis_sm < 1:
                category = FlightCategory.LIFR
            elif (ceiling_ft is not None and ceiling_ft < 1000) or vis_sm < 3:
                category = FlightCategory.IFR
            elif (ceiling_ft is not None and ceiling_ft <= 3000) or vis_sm <= 5:
                category = FlightCategory.MVFR
            else:
                category = FlightCategory.VFR

            if category.value > worst.value:
                worst = category

        return worst


@dataclass
class PIREP:
    """
    PIREP (Pilot Report).

    Weather observation reported by pilots in flight.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Report type
    is_urgent: bool = False  # UUA vs UA

    # Location
    location: str = ""  # Navaid or fix
    latitude: Optional[float] = None
    longitude: Optional[float] = None

    # Time
    observation_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Flight level
    altitude_ft: Optional[int] = None

    # Aircraft type
    aircraft_type: str = ""

    # Sky conditions
    sky_cover: Optional[str] = None
    cloud_bases_ft: Optional[int] = None
    cloud_tops_ft: Optional[int] = None

    # Weather
    weather: Optional[str] = None
    flight_visibility_sm: Optional[float] = None

    # Temperature
    temperature_c: Optional[float] = None

    # Wind
    wind_direction: Optional[int] = None
    wind_speed_kt: Optional[int] = None

    # Turbulence
    turbulence_intensity: TurbulenceIntensity = TurbulenceIntensity.NONE
    turbulence_type: Optional[str] = None  # CAT, LLWS, etc.
    turbulence_base_ft: Optional[int] = None
    turbulence_top_ft: Optional[int] = None

    # Icing
    icing_intensity: IcingIntensity = IcingIntensity.NONE
    icing_type: Optional[IcingType] = None
    icing_base_ft: Optional[int] = None
    icing_top_ft: Optional[int] = None

    # Remarks
    remarks: str = ""

    # Raw text
    raw_text: str = ""

    # Cache time
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def has_significant_turbulence(self) -> bool:
        """Check if turbulence is moderate or worse."""
        return self.turbulence_intensity.value >= TurbulenceIntensity.MODERATE.value

    @property
    def has_significant_icing(self) -> bool:
        """Check if icing is moderate or worse."""
        return self.icing_intensity.value >= IcingIntensity.MODERATE.value


@dataclass
class SIGMETArea:
    """Geographic area affected by a SIGMET."""

    # Polygon vertices (lat, lon pairs)
    vertices: list[tuple[float, float]] = field(default_factory=list)

    # Or bounded by navaids/fixes
    boundary_points: list[str] = field(default_factory=list)

    # Vertical extent
    base_ft: Optional[int] = None  # FL or feet MSL
    top_ft: Optional[int] = None

    def contains(self, lat: float, lon: float) -> bool:
        """Check if a point is within the SIGMET area (simplified)."""
        if not self.vertices:
            return False

        # Ray casting algorithm
        n = len(self.vertices)
        inside = False
        j = n - 1

        for i in range(n):
            xi, yi = self.vertices[i]
            xj, yj = self.vertices[j]

            if ((yi > lon) != (yj > lon)) and \
               (lat < (xj - xi) * (lon - yi) / (yj - yi) + xi):
                inside = not inside
            j = i

        return inside


@dataclass
class SIGMET:
    """
    SIGMET (Significant Meteorological Information).

    Advisory for significant weather hazards.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Identification
    sigmet_id: str = ""  # e.g., "SIGMET ALPHA 1"
    sigmet_type: SigmetType = SigmetType.NON_CONVECTIVE
    issuing_center: str = ""  # AWC, etc.

    # Validity
    valid_from: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    valid_to: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Affected area
    area: Optional[SIGMETArea] = None
    fir: str = ""  # Flight Information Region

    # Hazard
    hazard: str = ""  # Description of the hazard
    phenomenon: Optional[str] = None  # TS, TURB, ICE, VA, etc.

    # Movement
    movement_direction: Optional[int] = None  # Degrees
    movement_speed_kt: Optional[int] = None
    is_stationary: bool = False

    # Intensity change
    intensity_change: str = ""  # NC, WKN, INTSF

    # Raw text
    raw_text: str = ""

    # Cache time
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def is_convective(self) -> bool:
        return self.sigmet_type == SigmetType.CONVECTIVE

    @property
    def is_active(self) -> bool:
        now = datetime.now(timezone.utc)
        return self.valid_from <= now <= self.valid_to


@dataclass
class AIRMET:
    """
    AIRMET (Airmen's Meteorological Information).

    Advisory for weather hazards significant to light aircraft.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Identification
    airmet_id: str = ""
    airmet_type: SigmetType = SigmetType.AIRMET_SIERRA  # SIERRA, TANGO, ZULU

    # Validity
    valid_from: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    valid_to: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Affected area
    area: Optional[SIGMETArea] = None
    affected_states: list[str] = field(default_factory=list)

    # Hazard
    hazard: str = ""

    # For SIERRA (IFR)
    ceiling_below_ft: Optional[int] = None
    visibility_below_sm: Optional[float] = None

    # For TANGO (Turbulence)
    turbulence_intensity: TurbulenceIntensity = TurbulenceIntensity.NONE
    llws: bool = False  # Low-level wind shear

    # For ZULU (Icing)
    icing_intensity: IcingIntensity = IcingIntensity.NONE
    freezing_level_ft: Optional[int] = None

    # Raw text
    raw_text: str = ""

    # Cache time
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def is_active(self) -> bool:
        now = datetime.now(timezone.utc)
        return self.valid_from <= now <= self.valid_to


@dataclass
class WindsAloft:
    """
    Winds aloft forecast for a station.

    Contains wind direction, speed, and temperature at various altitudes.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    station_id: str = ""
    valid_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Forecast data by altitude (feet MSL)
    # Dict of altitude -> (direction, speed_kt, temp_c)
    levels: dict[int, tuple[Optional[int], int, Optional[int]]] = field(default_factory=dict)

    # Standard levels: 3000, 6000, 9000, 12000, 18000, 24000, 30000, 34000, 39000

    raw_text: str = ""
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def get_wind_at(self, altitude_ft: int) -> tuple[Optional[int], int]:
        """Get interpolated wind at altitude (direction, speed)."""
        if not self.levels:
            return None, 0

        # Find bracketing levels
        levels_sorted = sorted(self.levels.keys())

        if altitude_ft <= levels_sorted[0]:
            data = self.levels[levels_sorted[0]]
            return data[0], data[1]

        if altitude_ft >= levels_sorted[-1]:
            data = self.levels[levels_sorted[-1]]
            return data[0], data[1]

        # Interpolate
        for i in range(len(levels_sorted) - 1):
            low_alt = levels_sorted[i]
            high_alt = levels_sorted[i + 1]

            if low_alt <= altitude_ft <= high_alt:
                low_data = self.levels[low_alt]
                high_data = self.levels[high_alt]

                # Linear interpolation factor
                factor = (altitude_ft - low_alt) / (high_alt - low_alt)

                # Interpolate speed
                speed = int(low_data[1] + factor * (high_data[1] - low_data[1]))

                # Interpolate direction (handle wraparound)
                if low_data[0] is not None and high_data[0] is not None:
                    dir_diff = high_data[0] - low_data[0]
                    if dir_diff > 180:
                        dir_diff -= 360
                    elif dir_diff < -180:
                        dir_diff += 360
                    direction = int(low_data[0] + factor * dir_diff) % 360
                else:
                    direction = low_data[0] or high_data[0]

                return direction, speed

        return None, 0

    def get_temp_at(self, altitude_ft: int) -> Optional[int]:
        """Get interpolated temperature at altitude."""
        if not self.levels:
            return None

        levels_sorted = sorted(self.levels.keys())

        if altitude_ft <= levels_sorted[0]:
            return self.levels[levels_sorted[0]][2]

        if altitude_ft >= levels_sorted[-1]:
            return self.levels[levels_sorted[-1]][2]

        # Interpolate
        for i in range(len(levels_sorted) - 1):
            low_alt = levels_sorted[i]
            high_alt = levels_sorted[i + 1]

            if low_alt <= altitude_ft <= high_alt:
                low_temp = self.levels[low_alt][2]
                high_temp = self.levels[high_alt][2]

                if low_temp is not None and high_temp is not None:
                    factor = (altitude_ft - low_alt) / (high_alt - low_alt)
                    return int(low_temp + factor * (high_temp - low_temp))

        return None


@dataclass
class WeatherSummary:
    """
    Summary of weather conditions for an airport or area.

    Aggregates multiple weather products into an operational assessment.
    """

    station_id: str = ""
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Current conditions
    metar: Optional[METAR] = None
    taf: Optional[TAF] = None

    # Hazards
    sigmets: list[SIGMET] = field(default_factory=list)
    airmets: list[AIRMET] = field(default_factory=list)
    pireps: list[PIREP] = field(default_factory=list)

    # Winds aloft
    winds_aloft: Optional[WindsAloft] = None

    # Operational assessment
    flight_category: FlightCategory = FlightCategory.VFR
    hazard_level: str = "LOW"  # LOW, MODERATE, HIGH, SEVERE

    # Specific hazards present
    has_thunderstorms: bool = False
    has_icing: bool = False
    has_turbulence: bool = False
    has_low_visibility: bool = False
    has_low_ceiling: bool = False
    has_wind_shear: bool = False
    has_volcanic_ash: bool = False

    def assess_conditions(self) -> None:
        """Assess overall weather conditions."""
        # Start with METAR category
        if self.metar:
            self.flight_category = self.metar.flight_category

        # Check TAF for upcoming conditions
        if self.taf:
            worst_taf = self.taf.get_worst_category()
            if worst_taf.value > self.flight_category.value:
                self.flight_category = worst_taf

        # Reset hazard flags
        self.has_thunderstorms = False
        self.has_icing = False
        self.has_turbulence = False
        self.has_low_visibility = False
        self.has_low_ceiling = False
        self.has_wind_shear = False
        self.has_volcanic_ash = False

        # Check METAR for current hazards
        if self.metar:
            for wx in self.metar.weather:
                if WeatherPhenomenon.TS in wx.phenomena:
                    self.has_thunderstorms = True
                if WeatherPhenomenon.FG in wx.phenomena:
                    self.has_low_visibility = True

            if self.metar.visibility and self.metar.visibility.statute_miles < 3:
                self.has_low_visibility = True

            if self.metar.ceiling_ft and self.metar.ceiling_ft < 1000:
                self.has_low_ceiling = True

        # Check SIGMETs
        for sigmet in self.sigmets:
            if sigmet.is_active:
                if sigmet.is_convective:
                    self.has_thunderstorms = True
                if "TURB" in sigmet.hazard.upper():
                    self.has_turbulence = True
                if "ICE" in sigmet.hazard.upper() or "ICG" in sigmet.hazard.upper():
                    self.has_icing = True
                if "VA" in sigmet.hazard.upper() or "VOLCANIC" in sigmet.hazard.upper():
                    self.has_volcanic_ash = True

        # Check AIRMETs
        for airmet in self.airmets:
            if airmet.is_active:
                if airmet.airmet_type == SigmetType.AIRMET_SIERRA:
                    if airmet.ceiling_below_ft or airmet.visibility_below_sm:
                        self.has_low_visibility = True
                        self.has_low_ceiling = True
                elif airmet.airmet_type == SigmetType.AIRMET_TANGO:
                    self.has_turbulence = True
                    if airmet.llws:
                        self.has_wind_shear = True
                elif airmet.airmet_type == SigmetType.AIRMET_ZULU:
                    self.has_icing = True

        # Check PIREPs
        for pirep in self.pireps:
            if pirep.has_significant_turbulence:
                self.has_turbulence = True
            if pirep.has_significant_icing:
                self.has_icing = True

        # Determine overall hazard level
        self._compute_hazard_level()

    def _compute_hazard_level(self) -> None:
        """Compute overall hazard level."""
        if self.has_volcanic_ash:
            self.hazard_level = "SEVERE"
        elif self.has_thunderstorms or self.flight_category == FlightCategory.LIFR:
            self.hazard_level = "HIGH"
        elif self.has_icing or self.has_turbulence or self.flight_category == FlightCategory.IFR:
            self.hazard_level = "MODERATE"
        elif self.has_low_visibility or self.has_low_ceiling or self.flight_category == FlightCategory.MVFR:
            self.hazard_level = "LOW"
        else:
            self.hazard_level = "LOW"

    def get_briefing_text(self) -> str:
        """Generate a text weather briefing."""
        lines = [f"Weather Briefing for {self.station_id}"]
        lines.append(f"As of {self.timestamp.strftime('%Y-%m-%d %H:%MZ')}")
        lines.append("")

        # Current conditions
        if self.metar:
            lines.append(f"Current: {self.flight_category.name}")
            if self.metar.wind:
                lines.append(f"  Wind: {self.metar.wind}")
            if self.metar.visibility:
                lines.append(f"  Visibility: {self.metar.visibility}")
            if self.metar.ceiling_ft:
                lines.append(f"  Ceiling: {self.metar.ceiling_ft} ft AGL")
            if self.metar.temperature_c is not None:
                lines.append(f"  Temp/Dew: {self.metar.temperature_c}/{self.metar.dewpoint_c}C")
            lines.append("")

        # Hazards
        if self.hazard_level != "LOW":
            lines.append(f"Hazard Level: {self.hazard_level}")
            hazards = []
            if self.has_thunderstorms:
                hazards.append("Thunderstorms")
            if self.has_icing:
                hazards.append("Icing")
            if self.has_turbulence:
                hazards.append("Turbulence")
            if self.has_wind_shear:
                hazards.append("Wind Shear")
            if self.has_low_visibility:
                hazards.append("Low Visibility")
            if self.has_low_ceiling:
                hazards.append("Low Ceiling")
            if self.has_volcanic_ash:
                hazards.append("Volcanic Ash")
            if hazards:
                lines.append(f"  Hazards: {', '.join(hazards)}")
            lines.append("")

        # SIGMETs
        active_sigmets = [s for s in self.sigmets if s.is_active]
        if active_sigmets:
            lines.append(f"Active SIGMETs: {len(active_sigmets)}")
            for sig in active_sigmets[:3]:
                lines.append(f"  - {sig.sigmet_id}: {sig.hazard[:50]}")
            lines.append("")

        # Recent PIREPs
        if self.pireps:
            lines.append(f"Recent PIREPs: {len(self.pireps)}")
            for pirep in self.pireps[:3]:
                report = f"  - {pirep.aircraft_type} at FL{pirep.altitude_ft // 100 if pirep.altitude_ft else '???'}"
                if pirep.has_significant_turbulence:
                    report += f" TURB {pirep.turbulence_intensity.name}"
                if pirep.has_significant_icing:
                    report += f" ICE {pirep.icing_intensity.name}"
                lines.append(report)

        return "\n".join(lines)
