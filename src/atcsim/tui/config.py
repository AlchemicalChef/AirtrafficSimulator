"""
TUI configuration and constants.

Defines coordinate bounds, aircraft symbols, colors, and layout settings.
"""

from dataclasses import dataclass
from typing import Dict


# =============================================================================
# COORDINATE BOUNDS AND AREA PRESETS
# =============================================================================

from enum import Enum
from typing import NamedTuple


class AreaPreset(Enum):
    """Available radar display areas."""
    N90 = "n90"           # NY TRACON (JFK/LGA/EWR/TEB/HPN/FRG/CDW)
    PHL = "phl"           # Philadelphia TRACON
    MIDWEST = "midwest"   # Great Lakes region (DTW/CLE/PIT/IND/CMH/BUF)
    NORTHEAST = "northeast"  # Combined N90 + PHL corridor
    NATIONAL = "national"  # All TRACONs combined view


class AreaBounds(NamedTuple):
    """Geographic bounds for a radar area."""
    lat_min: float
    lat_max: float
    lon_min: float
    lon_max: float
    title: str


# =============================================================================
# NY TRACON (N90) - Extended for 7 airports
# =============================================================================

N90_LAT_MIN: float = 40.55
N90_LAT_MAX: float = 41.10
N90_LON_MIN: float = -74.35
N90_LON_MAX: float = -73.35

# N90 Airport reference points
JFK_LAT: float = 40.6413
JFK_LON: float = -73.7781

LGA_LAT: float = 40.7769
LGA_LON: float = -73.8740

EWR_LAT: float = 40.6895
EWR_LON: float = -74.1745

TEB_LAT: float = 40.8501
TEB_LON: float = -74.0608

HPN_LAT: float = 41.0670
HPN_LON: float = -73.7076

FRG_LAT: float = 40.7288
FRG_LON: float = -73.4134

CDW_LAT: float = 40.8752
CDW_LON: float = -74.2814

# =============================================================================
# PHILADELPHIA TRACON (PHL)
# =============================================================================

PHL_LAT_MIN: float = 39.70
PHL_LAT_MAX: float = 40.30
PHL_LON_MIN: float = -75.60
PHL_LON_MAX: float = -74.80

# PHL Airport reference points
PHL_LAT: float = 39.8721
PHL_LON: float = -75.2411

PNE_LAT: float = 40.0819  # Northeast Philadelphia
PNE_LON: float = -75.0105

TTN_LAT: float = 40.2767  # Trenton-Mercer
TTN_LON: float = -74.8135

ACY_LAT: float = 39.4576  # Atlantic City
ACY_LON: float = -74.5772

ILG_LAT: float = 39.6787  # Wilmington
ILG_LON: float = -75.6065

# =============================================================================
# MIDWEST / GREAT LAKES REGION
# =============================================================================

MIDWEST_LAT_MIN: float = 39.50
MIDWEST_LAT_MAX: float = 43.00
MIDWEST_LON_MIN: float = -86.50
MIDWEST_LON_MAX: float = -78.50

# Midwest Airport reference points
DTW_LAT: float = 42.2124  # Detroit Metro
DTW_LON: float = -83.3534

CLE_LAT: float = 41.4117  # Cleveland Hopkins
CLE_LON: float = -81.8498

PIT_LAT: float = 40.4915  # Pittsburgh
PIT_LON: float = -80.2329

IND_LAT: float = 39.7173  # Indianapolis
IND_LON: float = -86.2944

CMH_LAT: float = 39.9980  # Columbus
CMH_LON: float = -82.8919

BUF_LAT: float = 42.9405  # Buffalo
BUF_LON: float = -78.7322

DAY_LAT: float = 39.9024  # Dayton
DAY_LON: float = -84.2194

CVG_LAT: float = 39.0489  # Cincinnati
CVG_LON: float = -84.6678

# =============================================================================
# NORTHEAST CORRIDOR (N90 + PHL combined view)
# =============================================================================

NORTHEAST_LAT_MIN: float = 39.40
NORTHEAST_LAT_MAX: float = 41.20
NORTHEAST_LON_MIN: float = -75.70
NORTHEAST_LON_MAX: float = -73.30

# =============================================================================
# NATIONAL (All TRACONs combined)
# =============================================================================

NATIONAL_LAT_MIN: float = 39.00  # South of Cincinnati
NATIONAL_LAT_MAX: float = 43.50  # North of Buffalo
NATIONAL_LON_MIN: float = -87.00  # West of Indianapolis
NATIONAL_LON_MAX: float = -72.50  # East of Long Island (FRG is at -73.41)

# =============================================================================
# AREA BOUNDS DEFINITIONS
# =============================================================================

AREA_BOUNDS: dict[AreaPreset, AreaBounds] = {
    AreaPreset.N90: AreaBounds(
        lat_min=N90_LAT_MIN,
        lat_max=N90_LAT_MAX,
        lon_min=N90_LON_MIN,
        lon_max=N90_LON_MAX,
        title="NY TRACON (JFK/LGA/EWR/TEB/HPN/FRG/CDW)",
    ),
    AreaPreset.PHL: AreaBounds(
        lat_min=PHL_LAT_MIN,
        lat_max=PHL_LAT_MAX,
        lon_min=PHL_LON_MIN,
        lon_max=PHL_LON_MAX,
        title="PHL TRACON (PHL/PNE/TTN/ILG)",
    ),
    AreaPreset.MIDWEST: AreaBounds(
        lat_min=MIDWEST_LAT_MIN,
        lat_max=MIDWEST_LAT_MAX,
        lon_min=MIDWEST_LON_MIN,
        lon_max=MIDWEST_LON_MAX,
        title="Great Lakes (DTW/CLE/PIT/IND/CMH/BUF)",
    ),
    AreaPreset.NORTHEAST: AreaBounds(
        lat_min=NORTHEAST_LAT_MIN,
        lat_max=NORTHEAST_LAT_MAX,
        lon_min=NORTHEAST_LON_MIN,
        lon_max=NORTHEAST_LON_MAX,
        title="Northeast Corridor (NYC-PHL)",
    ),
    AreaPreset.NATIONAL: AreaBounds(
        lat_min=NATIONAL_LAT_MIN,
        lat_max=NATIONAL_LAT_MAX,
        lon_min=NATIONAL_LON_MIN,
        lon_max=NATIONAL_LON_MAX,
        title="National (N90/PHL/MIDWEST)",
    ),
}

# Default area for backwards compatibility
LAT_MIN: float = N90_LAT_MIN
LAT_MAX: float = N90_LAT_MAX
LON_MIN: float = N90_LON_MIN
LON_MAX: float = N90_LON_MAX

# =============================================================================
# AIRPORT DEFINITIONS BY AREA
# =============================================================================

# N90 airports
AIRPORTS_N90: dict[str, tuple[float, float, str]] = {
    "JFK": (JFK_LAT, JFK_LON, "[JFK]"),
    "LGA": (LGA_LAT, LGA_LON, "[LGA]"),
    "EWR": (EWR_LAT, EWR_LON, "[EWR]"),
    "TEB": (TEB_LAT, TEB_LON, "[TEB]"),
    "HPN": (HPN_LAT, HPN_LON, "[HPN]"),
    "FRG": (FRG_LAT, FRG_LON, "[FRG]"),
    "CDW": (CDW_LAT, CDW_LON, "[CDW]"),
}

# PHL airports
AIRPORTS_PHL: dict[str, tuple[float, float, str]] = {
    "PHL": (PHL_LAT, PHL_LON, "[PHL]"),
    "PNE": (PNE_LAT, PNE_LON, "[PNE]"),
    "TTN": (TTN_LAT, TTN_LON, "[TTN]"),
    "ILG": (ILG_LAT, ILG_LON, "[ILG]"),
}

# Midwest airports
AIRPORTS_MIDWEST: dict[str, tuple[float, float, str]] = {
    "DTW": (DTW_LAT, DTW_LON, "[DTW]"),
    "CLE": (CLE_LAT, CLE_LON, "[CLE]"),
    "PIT": (PIT_LAT, PIT_LON, "[PIT]"),
    "IND": (IND_LAT, IND_LON, "[IND]"),
    "CMH": (CMH_LAT, CMH_LON, "[CMH]"),
    "BUF": (BUF_LAT, BUF_LON, "[BUF]"),
    "DAY": (DAY_LAT, DAY_LON, "[DAY]"),
    "CVG": (CVG_LAT, CVG_LON, "[CVG]"),
}

# Northeast corridor airports (combined)
AIRPORTS_NORTHEAST: dict[str, tuple[float, float, str]] = {
    **AIRPORTS_N90,
    **AIRPORTS_PHL,
}

# National airports (all TRACONs)
AIRPORTS_NATIONAL: dict[str, tuple[float, float, str]] = {
    **AIRPORTS_N90,
    **AIRPORTS_PHL,
    **AIRPORTS_MIDWEST,
}

# Airports by area
AIRPORTS_BY_AREA: dict[AreaPreset, dict[str, tuple[float, float, str]]] = {
    AreaPreset.N90: AIRPORTS_N90,
    AreaPreset.PHL: AIRPORTS_PHL,
    AreaPreset.MIDWEST: AIRPORTS_MIDWEST,
    AreaPreset.NORTHEAST: AIRPORTS_NORTHEAST,
    AreaPreset.NATIONAL: AIRPORTS_NATIONAL,
}

# Default airports (N90 for backwards compatibility)
AIRPORTS: dict[str, tuple[float, float, str]] = AIRPORTS_N90


# =============================================================================
# AIRCRAFT SYMBOLS
# =============================================================================

# Direction arrows (8-point compass, starting from North going clockwise)
DIRECTION_ARROWS: tuple[str, ...] = ('↑', '↗', '→', '↘', '↓', '↙', '←', '↖')

# Aircraft symbols by state
SYMBOL_DEPARTURE_GROUND: str = '+'
SYMBOL_DEPARTURE_AIRBORNE: str = '^'
SYMBOL_ARRIVAL: str = 'v'
SYMBOL_FINAL_APPROACH: str = '*'
SYMBOL_HOLDING: str = '@'
SYMBOL_EMERGENCY: str = '!'
SYMBOL_OVERFLIGHT: str = '-'
SYMBOL_CRUISE: str = '='
SYMBOL_CONFLICT: str = 'X'

# Vertical speed trend indicators
TREND_CLIMBING: str = '↑'
TREND_DESCENDING: str = '↓'
TREND_LEVEL: str = '-'

# Airport marker
AIRPORT_MARKER: str = '[JFK]'


# =============================================================================
# COLORS (Rich markup)
# =============================================================================

COLOR_DEPARTURE_GROUND: str = 'cyan'
COLOR_DEPARTURE_AIRBORNE: str = 'green'
COLOR_ARRIVAL: str = 'yellow'
COLOR_FINAL_APPROACH: str = 'bright_yellow'
COLOR_HOLDING: str = 'magenta'
COLOR_EMERGENCY: str = 'bold red'
COLOR_EMERGENCY_FLASH: str = 'bold bright_red on red'  # Bright flash phase
COLOR_EMERGENCY_DIM: str = 'dim red'  # Dim phase (between flashes)
COLOR_OVERFLIGHT: str = 'dim'
COLOR_CRUISE: str = 'blue'
COLOR_CONFLICT: str = 'red'
COLOR_AIRPORT: str = 'white'

# Event log colors by category and severity
EVENT_COLORS: Dict[str, Dict[str, str]] = {
    'SAFETY': {
        'CRITICAL': 'bold red',
        'WARNING': 'yellow',
        'INFO': 'yellow',
    },
    'CLEARANCE': {
        'CRITICAL': 'bold cyan',
        'WARNING': 'cyan',
        'INFO': 'cyan',
    },
    'WEATHER': {
        'CRITICAL': 'bold magenta',
        'WARNING': 'magenta',
        'INFO': 'magenta',
    },
    'CREW': {
        'CRITICAL': 'bold orange1',
        'WARNING': 'orange1',
        'INFO': 'dim',
    },
    'SYSTEM': {
        'CRITICAL': 'bold white',
        'WARNING': 'white',
        'INFO': 'dim',
    },
    'FLIGHT': {
        'CRITICAL': 'bold green',
        'WARNING': 'green',
        'INFO': 'dim green',
    },
}

# Workload bar colors
WORKLOAD_LOW: str = 'green'
WORKLOAD_MODERATE: str = 'yellow'
WORKLOAD_HIGH: str = 'orange1'
WORKLOAD_CRITICAL: str = 'red'


# =============================================================================
# LAYOUT CONFIGURATION
# =============================================================================

@dataclass
class RadarScopeConfig:
    """Configuration for the radar scope display."""

    width: int = 120
    height: int = 36  # Matches layout main area (38) minus panel border (2)
    lat_min: float = LAT_MIN
    lat_max: float = LAT_MAX
    lon_min: float = LON_MIN
    lon_max: float = LON_MAX
    show_data_blocks: bool = True
    show_airport_marker: bool = True
    background_char: str = ' '
    area: AreaPreset = AreaPreset.N90
    title: str = "NY TRACON (JFK/LGA/EWR/TEB/HPN/FRG/CDW)"

    @classmethod
    def for_area(cls, area: AreaPreset, **kwargs) -> "RadarScopeConfig":
        """
        Create a RadarScopeConfig for a specific area.

        Args:
            area: The area preset to use
            **kwargs: Additional config overrides

        Returns:
            RadarScopeConfig configured for the specified area
        """
        bounds = AREA_BOUNDS[area]
        return cls(
            lat_min=bounds.lat_min,
            lat_max=bounds.lat_max,
            lon_min=bounds.lon_min,
            lon_max=bounds.lon_max,
            area=area,
            title=bounds.title,
            **kwargs,
        )

    def get_airports(self) -> dict[str, tuple[float, float, str]]:
        """Get the airports for this config's area."""
        return AIRPORTS_BY_AREA.get(self.area, AIRPORTS_N90)


@dataclass
class TUIConfig:
    """Configuration for the full TUI layout."""

    refresh_rate: float = 4.0  # FPS
    status_bar_height: int = 1
    event_log_height: int = 6
    metrics_bar_height: int = 2
    radar_ratio: int = 3
    panels_ratio: int = 2
    max_event_entries: int = 100


# Default configurations
DEFAULT_RADAR_CONFIG = RadarScopeConfig()
DEFAULT_TUI_CONFIG = TUIConfig()

# Area-specific radar configurations
RADAR_CONFIG_N90 = RadarScopeConfig.for_area(AreaPreset.N90)
RADAR_CONFIG_PHL = RadarScopeConfig.for_area(AreaPreset.PHL)
RADAR_CONFIG_MIDWEST = RadarScopeConfig.for_area(AreaPreset.MIDWEST)
RADAR_CONFIG_NORTHEAST = RadarScopeConfig.for_area(AreaPreset.NORTHEAST)
RADAR_CONFIG_NATIONAL = RadarScopeConfig.for_area(AreaPreset.NATIONAL)

# List of all radar configs for cycling through views
RADAR_CONFIGS = [
    RADAR_CONFIG_NATIONAL,   # 1 - National (default, shows all)
    RADAR_CONFIG_N90,        # 2 - NY TRACON
    RADAR_CONFIG_PHL,        # 3 - Philadelphia TRACON
    RADAR_CONFIG_MIDWEST,    # 4 - Midwest
    RADAR_CONFIG_NORTHEAST,  # 5 - Northeast Corridor
]


# =============================================================================
# UTILITY FUNCTIONS
# =============================================================================

def heading_to_arrow(heading: float) -> str:
    """
    Convert heading (0-360 degrees) to a direction arrow.

    Args:
        heading: Heading in degrees (0 = North, 90 = East, etc.)

    Returns:
        Unicode arrow character
    """
    # Normalize heading to 0-360
    heading = heading % 360
    # Each sector is 45 degrees, offset by 22.5 degrees
    sector = int((heading + 22.5) / 45) % 8
    return DIRECTION_ARROWS[sector]


def altitude_to_display(altitude_msl: float) -> str:
    """
    Convert altitude to display format.

    Args:
        altitude_msl: Altitude in feet MSL

    Returns:
        Formatted altitude string (e.g., "350" for FL350, "25" for 2500ft)
    """
    if altitude_msl >= 18000:
        # Flight level
        return f"{int(altitude_msl / 100)}"
    elif altitude_msl >= 1000:
        # Thousands
        return f"{int(altitude_msl / 100)}"
    else:
        # Ground or low altitude
        return "GND" if altitude_msl < 100 else f"{int(altitude_msl / 100)}"


def vertical_speed_trend(vertical_speed: float, threshold: float = 100.0) -> str:
    """
    Get vertical speed trend indicator.

    Args:
        vertical_speed: Vertical speed in feet per minute
        threshold: Minimum VS to show as climbing/descending

    Returns:
        Trend indicator character
    """
    if vertical_speed > threshold:
        return TREND_CLIMBING
    elif vertical_speed < -threshold:
        return TREND_DESCENDING
    else:
        return TREND_LEVEL


def workload_to_color(ratio: float) -> str:
    """
    Get color for workload ratio.

    Args:
        ratio: Workload ratio (0.0 to 1.0+)

    Returns:
        Rich color string
    """
    if ratio < 0.3:
        return WORKLOAD_LOW
    elif ratio < 0.6:
        return WORKLOAD_MODERATE
    elif ratio < 0.8:
        return WORKLOAD_HIGH
    else:
        return WORKLOAD_CRITICAL


def make_progress_bar(ratio: float, width: int = 10) -> str:
    """
    Create a simple ASCII progress bar.

    Args:
        ratio: Fill ratio (0.0 to 1.0)
        width: Total bar width in characters

    Returns:
        Progress bar string like "[====    ]"
    """
    ratio = max(0.0, min(1.0, ratio))
    filled = int(ratio * (width - 2))
    empty = (width - 2) - filled
    return f"[{'=' * filled}{' ' * empty}]"


def make_sparkline(values: list[float], width: int = 10) -> str:
    """
    Create a Unicode sparkline from values.

    Args:
        values: List of numeric values
        width: Number of characters in output

    Returns:
        Sparkline string using Unicode block characters
    """
    if not values:
        return ' ' * width

    # Block characters from empty to full
    blocks = ' ▁▂▃▄▅▆▇█'

    # Normalize values to 0-8 range
    min_val = min(values)
    max_val = max(values)
    range_val = max_val - min_val if max_val != min_val else 1

    # Sample or pad to fit width
    if len(values) > width:
        # Sample evenly
        step = len(values) / width
        sampled = [values[int(i * step)] for i in range(width)]
    else:
        # Pad with last value
        sampled = values + [values[-1]] * (width - len(values))

    # Convert to block characters
    result = ''
    for val in sampled[:width]:
        normalized = (val - min_val) / range_val
        block_idx = int(normalized * 8)
        block_idx = max(0, min(8, block_idx))
        result += blocks[block_idx]

    return result
