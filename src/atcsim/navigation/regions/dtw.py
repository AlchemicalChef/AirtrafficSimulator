"""
Detroit TRACON (D21) navigation data.

Includes fixes, navaids, and coordination points for:
- KDTW (Detroit Metropolitan Wayne County)
- KYIP (Willow Run)
- KDET (Coleman A. Young/Detroit City)
- KPTK (Oakland County International)
"""

from atcsim.entities.aircraft import Position3D
from atcsim.navigation.waypoint import (
    Fix,
    FixType,
    Navaid,
    NavaidType,
    NavaidClass,
)

# =============================================================================
# DETROIT AREA FIXES
# =============================================================================

DTW_FIXES: dict[str, tuple[float, float]] = {
    # KDTW Arrival corner posts
    "SLINE": (42.4000, -83.0000),  # NE - from CLE/BUF
    "FRAKL": (41.7500, -83.5000),  # SW - from IND/Toledo
    "HARWL": (42.0000, -82.5000),  # E - from CLE
    "LAKER": (42.6000, -83.8000),  # NW - from Chicago

    # RNAV STAR waypoints - SLINE arrivals (from east)
    "BELLF": (42.3500, -83.1000),
    "MISTR": (42.3000, -83.2000),
    "QUIKY": (42.2500, -83.3000),
    "FIXXD": (42.2000, -83.4000),

    # RNAV STAR waypoints - FRAKL arrivals (from southwest)
    "TOLDO": (41.8000, -83.4500),
    "ANNBR": (42.0833, -83.7500),
    "YPSIL": (42.2333, -83.5500),
    "WIXOM": (42.5167, -83.5333),

    # RNAV STAR waypoints - LAKER arrivals (from northwest)
    "FLNTT": (43.0167, -83.7500),
    "LAPIR": (43.0500, -83.2667),
    "PONTI": (42.6667, -83.2833),
    "BLMFD": (42.5833, -83.3667),

    # SID waypoints - SLINE departure (east)
    "DXRAY": (42.3333, -83.0500),
    "POTER": (42.3667, -82.9500),
    "MUNSE": (42.4000, -82.8500),
    "RNWIK": (42.4333, -82.7500),

    # SID waypoints - KSTNO departure (south)
    "KSTNO": (41.8667, -83.5500),
    "ADRYN": (41.8000, -83.6500),
    "BEVLY": (41.7333, -83.7500),
    "TOLDZ": (41.6667, -83.8500),

    # SID waypoints - DETRT departure (north)
    "DETRT": (42.5500, -83.1500),
    "PNIAC": (42.6333, -83.2000),
    "OARVL": (42.7167, -83.2500),
    "LAYOV": (42.8000, -83.3000),

    # SID waypoints - LAKER departure (west)
    "WSTLD": (42.3333, -83.6500),
    "GRLAS": (42.3000, -83.8000),
    "TOLED": (41.9500, -83.8500),
    "BRYEN": (41.8500, -84.0000),

    # Final approach fixes
    "BOIRN": (42.2500, -83.3667),  # ILS RWY 22L
    "PETEE": (42.2333, -83.3833),  # ILS RWY 22R
    "BAWER": (42.1667, -83.2833),  # ILS RWY 4R
    "GRIFF": (42.1833, -83.2667),  # ILS RWY 4L
    "KELTN": (42.2333, -83.2333),  # ILS RWY 3L/21R
    "WYOMI": (42.2000, -83.4167),  # ILS RWY 27

    # Intermediate fixes
    "ROMUL": (42.2167, -83.4000),
    "CANTN": (42.3000, -83.4667),
    "WAYNE": (42.2833, -83.3833),
    "METRP": (42.2167, -83.3500),

    # Missed approach points
    "DTWHL": (42.2833, -83.5000),  # DTW holding
    "METHL": (42.3500, -83.4500),  # Alternate holding

    # Willow Run (KYIP) fixes
    "WILOH": (42.2378, -83.5303),
    "RNWAY": (42.2167, -83.5500),
    "BELLV": (42.2500, -83.4833),

    # Coleman Young/Detroit City (KDET) fixes
    "CITYY": (42.4092, -83.0097),
    "RIVFR": (42.4333, -83.0333),
    "GRSPN": (42.3833, -82.9833),

    # Oakland County (KPTK) fixes
    "OAKLD": (42.6655, -83.4200),
    "WATRV": (42.7000, -83.4500),
    "SYLVN": (42.6333, -83.3667),

    # Additional enroute fixes
    "RAALF": (42.1500, -83.2000),
    "GRDEV": (42.3833, -83.4000),
    "PLYMT": (42.3667, -83.4667),
    "NVONL": (42.4500, -83.5500),
}


def create_dtw_fixes() -> dict[str, Fix]:
    """Create Detroit area navigation fixes."""
    fixes = {}
    for identifier, (lat, lon) in DTW_FIXES.items():
        # Corner posts and key coordination points are compulsory reporting
        is_compulsory = identifier in {
            "SLINE", "FRAKL", "HARWL", "LAKER",
            "PISTN"  # Inter-TRACON coordination
        }

        # Determine state based on position
        if lon < -84.0:
            state = "IN"
        elif lat > 42.5 and lon > -83.0:
            state = "ON"  # Ontario, Canada (near border)
        else:
            state = "MI"

        fixes[identifier] = Fix(
            identifier=identifier,
            position=Position3D(lat, lon, 0),
            fix_type=FixType.RNAV,
            artcc="ZOB",  # Cleveland Center covers DTW
            is_compulsory_reporting=is_compulsory,
            state=state,
        )
    return fixes


# =============================================================================
# DETROIT AREA NAVAIDS
# =============================================================================

DTW_NAVAIDS: dict[str, tuple[float, float, float, NavaidType]] = {
    # Primary navaids
    "DTW": (42.2167, -83.3500, 113.8, NavaidType.VOR_DME),   # Detroit Metro VOR
    "PMM": (42.6667, -83.4167, 111.0, NavaidType.VOR_DME),   # Pontiac VOR
    "DXO": (41.9500, -83.4333, 114.4, NavaidType.VOR_DME),   # Dearborn VOR
    "AZO": (42.2350, -85.5519, 110.2, NavaidType.VORTAC),    # Kalamazoo VORTAC

    # Nearby high-altitude navaids
    "JXN": (42.2589, -84.4592, 114.8, NavaidType.VORTAC),    # Jackson VORTAC
    "FNT": (42.9656, -83.7431, 112.4, NavaidType.VORTAC),    # Flint VORTAC
    "LAN": (42.7783, -84.5878, 116.0, NavaidType.VORTAC),    # Lansing VORTAC
    "TOL": (41.5886, -83.8078, 114.0, NavaidType.VORTAC),    # Toledo VORTAC

    # ILS/Localizers for KDTW
    "IDTW": (42.2167, -83.3500, 109.9, NavaidType.ILS),      # ILS RWY 4R
    "IDTL": (42.2167, -83.3500, 111.5, NavaidType.ILS),      # ILS RWY 4L
    "ITWO": (42.2167, -83.3500, 108.5, NavaidType.ILS),      # ILS RWY 22L
    "ITWR": (42.2167, -83.3500, 110.7, NavaidType.ILS),      # ILS RWY 22R
    "ITRI": (42.2167, -83.3500, 109.1, NavaidType.ILS),      # ILS RWY 21L
    "ITRL": (42.2167, -83.3500, 110.3, NavaidType.ILS),      # ILS RWY 3R

    # NDBs (legacy)
    "DTW": (42.2167, -83.3500, 227.0, NavaidType.NDB),       # Detroit NDB
    "YIP": (42.2378, -83.5303, 275.0, NavaidType.NDB),       # Willow Run NDB
}


def create_dtw_navaids() -> dict[str, Navaid]:
    """Create Detroit area navigation aids."""
    navaids = {}
    for identifier, (lat, lon, freq, nav_type) in DTW_NAVAIDS.items():
        # Determine navaid class
        if nav_type in (NavaidType.VOR, NavaidType.VORTAC, NavaidType.VOR_DME):
            nav_class = NavaidClass.HIGH
        else:
            nav_class = NavaidClass.TERMINAL

        navaids[identifier] = Navaid(
            identifier=identifier,
            name=identifier,
            navaid_type=nav_type,
            position=Position3D(lat, lon, 0),
            frequency=freq,
            artcc="ZOB",
            navaid_class=nav_class,
        )
    return navaids


# =============================================================================
# INTER-TRACON COORDINATION FIXES
# =============================================================================

DTW_COORDINATION_FIXES: dict[str, tuple[float, float]] = {
    # D21 <-> CLE coordination
    "HARWL": (42.0000, -82.5000),  # Primary eastbound to CLE
    "PISTN": (41.4000, -82.0000),  # Secondary eastbound

    # D21 <-> IND coordination
    "SLINE": (42.4000, -83.0000),  # From northeast
    "FRAKL": (41.7500, -83.5000),  # Primary southwest to IND

    # D21 <-> Chicago coordination
    "LAKER": (42.6000, -83.8000),  # Primary northwest

    # D21 <-> Toronto coordination
    "RNWIK": (42.4333, -82.7500),  # Northeast to Canada
}


def create_dtw_coordination_fixes() -> dict[str, Fix]:
    """Create Detroit inter-TRACON coordination fixes."""
    fixes = {}
    for identifier, (lat, lon) in DTW_COORDINATION_FIXES.items():
        fixes[identifier] = Fix(
            identifier=identifier,
            position=Position3D(lat, lon, 0),
            fix_type=FixType.ARTCC_BDRY,
            artcc="ZOB",
            is_compulsory_reporting=True,
            state="MI",
        )
    return fixes
