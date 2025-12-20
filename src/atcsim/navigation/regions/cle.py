"""
Cleveland TRACON (CLE) navigation data.

Includes fixes, navaids, and coordination points for:
- KCLE (Cleveland Hopkins International)
- KBKL (Burke Lakefront)
- KCGF (Cuyahoga County)
- KLPR (Lorain County Regional)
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
# CLEVELAND AREA FIXES
# =============================================================================

CLE_FIXES: dict[str, tuple[float, float]] = {
    # KCLE Arrival corner posts
    "ZAAPA": (41.8833, -81.2500),  # NE - from BUF/N90
    "BRWNZ": (41.5234, -81.6892),  # SW - downtown area
    "MOONY": (41.2833, -81.3333),  # S - from PIT/CMH
    "BOSCO": (41.3500, -82.0833),  # W - from DTW

    # RNAV STAR waypoints - ZAAPA arrivals (from east)
    "DRYER": (41.8000, -81.3500),
    "SPRIW": (41.7167, -81.4333),
    "JEBBY": (41.6333, -81.5167),
    "OZZZI": (41.5500, -81.6000),

    # RNAV STAR waypoints - MOONY arrivals (from south)
    "GANEY": (41.3333, -81.3833),
    "FURGS": (41.3833, -81.4500),
    "PABOB": (41.4333, -81.5167),
    "CUTTA": (41.4833, -81.5833),

    # RNAV STAR waypoints - BOSCO arrivals (from west)
    "PISTN": (41.4000, -82.0000),
    "HARWL": (41.4333, -81.9167),
    "JMACK": (41.4667, -81.8333),
    "WYNDE": (41.5000, -81.7500),

    # SID waypoints - CAVVS departure (east)
    "CAVVS": (41.5167, -81.2500),
    "DRLLR": (41.5500, -81.1667),
    "HRMNY": (41.5833, -81.0833),
    "STEER": (41.6167, -81.0000),

    # SID waypoints - HATEE departure (south)
    "HATEE": (41.3167, -81.7833),
    "VIYYA": (41.2500, -81.8167),
    "POIZE": (41.1833, -81.8500),
    "JORAY": (41.1167, -81.8833),

    # SID waypoints - KAYLN departure (west)
    "KAYLN": (41.5000, -82.0000),
    "CLEPN": (41.4667, -82.1667),
    "TRDEE": (41.4333, -82.3333),
    "AIRMN": (41.4000, -82.5000),

    # SID waypoints - LANNS departure (north)
    "LANNS": (41.7000, -81.8000),
    "RRCHD": (41.7667, -81.7500),
    "PLYRR": (41.8333, -81.7000),
    "LAKEE": (41.9000, -81.6500),

    # Final approach fixes
    "TYKES": (41.4667, -81.6500),  # ILS RWY 24L
    "BRDMN": (41.4833, -81.6667),  # ILS RWY 24R
    "CRILE": (41.4000, -81.7833),  # ILS RWY 6L
    "AUBRN": (41.3833, -81.7667),  # ILS RWY 6R

    # Intermediate fixes
    "ADANE": (41.5333, -81.5833),
    "GRDEN": (41.4833, -81.6167),
    "LKWOD": (41.4833, -81.8000),
    "BEREA": (41.3667, -81.8500),

    # Missed approach points
    "CLELN": (41.4500, -81.9333),  # CLE holding
    "ERRCA": (41.5167, -81.8667),  # Alternate holding

    # Burke Lakefront (KBKL) fixes
    "LKFRT": (41.5167, -81.6833),
    "ERIEV": (41.5333, -81.6500),
    "DWNTN": (41.5000, -81.6667),

    # Cuyahoga County (KCGF) fixes
    "CUYHG": (41.5650, -81.4867),
    "SOLON": (41.4000, -81.4333),
    "AURRA": (41.3167, -81.3500),

    # Lorain County (KLPR) fixes
    "LORIN": (41.3444, -82.1775),
    "ELRIA": (41.3833, -82.1167),
    "AVONL": (41.4500, -82.0167),
}


def create_cle_fixes() -> dict[str, Fix]:
    """Create Cleveland area navigation fixes."""
    fixes = {}
    for identifier, (lat, lon) in CLE_FIXES.items():
        # Corner posts and key coordination points are compulsory reporting
        is_compulsory = identifier in {
            "ZAAPA", "BRWNZ", "MOONY", "BOSCO",
            "PISTN", "HARWL"  # Inter-TRACON coordination
        }

        # Determine state based on position
        if lon < -82.5:
            state = "MI"
        elif lat > 42.0:
            state = "MI"
        else:
            state = "OH"

        fixes[identifier] = Fix(
            identifier=identifier,
            position=Position3D(lat, lon, 0),
            fix_type=FixType.RNAV,
            artcc="ZOB",  # Cleveland Center
            is_compulsory_reporting=is_compulsory,
            state=state,
        )
    return fixes


# =============================================================================
# CLEVELAND AREA NAVAIDS
# =============================================================================

CLE_NAVAIDS: dict[str, tuple[float, float, float, NavaidType]] = {
    # Primary navaids
    "CXR": (41.4112, -81.8493, 115.3, NavaidType.VOR_DME),   # Cleveland Hopkins VOR
    "BKL": (41.5175, -81.6833, 114.2, NavaidType.VOR_DME),   # Burke Lakefront VOR
    "CGF": (41.5650, -81.4867, 111.6, NavaidType.VOR_DME),   # Cuyahoga County VOR
    "VNY": (41.2500, -82.0333, 113.8, NavaidType.VOR_DME),   # Vermilion VOR

    # Nearby high-altitude navaids
    "YNG": (41.2608, -80.6781, 112.7, NavaidType.VORTAC),    # Youngstown VORTAC
    "MFD": (40.8214, -82.5164, 114.6, NavaidType.VORTAC),    # Mansfield VORTAC
    "AIR": (40.9753, -81.4419, 117.2, NavaidType.VORTAC),    # Akron VORTAC
    "ERI": (42.0833, -80.1767, 114.0, NavaidType.VORTAC),    # Erie VORTAC

    # ILS/Localizers for KCLE
    "ICLE": (41.4097, -81.8478, 109.5, NavaidType.ILS),      # ILS RWY 24L
    "ICLR": (41.4139, -81.8478, 108.7, NavaidType.ILS),      # ILS RWY 24R
    "ISIX": (41.4097, -81.8061, 111.3, NavaidType.ILS),      # ILS RWY 6L
    "ISXR": (41.4139, -81.8061, 110.1, NavaidType.ILS),      # ILS RWY 6R

    # NDBs (legacy)
    "CLE": (41.4097, -81.8478, 260.0, NavaidType.NDB),       # Cleveland NDB
    "LKF": (41.5175, -81.6833, 382.0, NavaidType.NDB),       # Burke Lakefront NDB
}


def create_cle_navaids() -> dict[str, Navaid]:
    """Create Cleveland area navigation aids."""
    navaids = {}
    for identifier, (lat, lon, freq, nav_type) in CLE_NAVAIDS.items():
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

CLE_COORDINATION_FIXES: dict[str, tuple[float, float]] = {
    # CLE <-> DTW (D21) coordination
    "PISTN": (41.4000, -82.0000),  # Primary westbound
    "HARWL": (41.4333, -81.9167),  # Secondary westbound

    # CLE <-> BUF coordination
    "DUNKS": (42.1000, -81.0000),  # Primary northbound
    "RAYNR": (42.0500, -81.2000),  # Secondary northbound

    # CLE <-> PIT coordination
    "MOONY": (41.2833, -81.3333),  # Primary southeast
    "ZAAPA": (41.8833, -81.2500),  # Secondary east

    # CLE <-> CMH coordination
    "BOSCO": (41.3500, -82.0833),  # Primary south to CMH
    "BRWNZ": (41.5234, -81.6892),  # Alternate route
}


def create_cle_coordination_fixes() -> dict[str, Fix]:
    """Create Cleveland inter-TRACON coordination fixes."""
    fixes = {}
    for identifier, (lat, lon) in CLE_COORDINATION_FIXES.items():
        fixes[identifier] = Fix(
            identifier=identifier,
            position=Position3D(lat, lon, 0),
            fix_type=FixType.ARTCC_BDRY,
            artcc="ZOB",
            is_compulsory_reporting=True,
            state="OH",
        )
    return fixes
