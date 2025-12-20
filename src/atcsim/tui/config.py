"""
TUI configuration and constants.

Defines coordinate bounds, aircraft symbols, colors, and layout settings.
"""

from dataclasses import dataclass
from typing import Dict


# =============================================================================
# COORDINATE BOUNDS (NY TRACON area - Extended for 7 airports)
# =============================================================================

# Extended to include all 7 airports (JFK/LGA/EWR/TEB/HPN/FRG/CDW)
LAT_MIN: float = 40.55
LAT_MAX: float = 41.10  # Extended north for KHPN
LON_MIN: float = -74.35  # Extended west for KCDW
LON_MAX: float = -73.35  # Extended east for KFRG

# Airport reference points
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

# All airports for rendering
AIRPORTS: dict[str, tuple[float, float, str]] = {
    "JFK": (JFK_LAT, JFK_LON, "[JFK]"),
    "LGA": (LGA_LAT, LGA_LON, "[LGA]"),
    "EWR": (EWR_LAT, EWR_LON, "[EWR]"),
    "TEB": (TEB_LAT, TEB_LON, "[TEB]"),
    "HPN": (HPN_LAT, HPN_LON, "[HPN]"),
    "FRG": (FRG_LAT, FRG_LON, "[FRG]"),
    "CDW": (CDW_LAT, CDW_LON, "[CDW]"),
}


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
