"""
Indianapolis TRACON (IND) navigation data.

Includes fixes, navaids, and coordination points for:
- KIND (Indianapolis International)
- KEYE (Eagle Creek Airpark)
- KMQJ (Indianapolis Regional/Mt Comfort)
- KTYQ (Terry Airport)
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
# INDIANAPOLIS AREA FIXES
# =============================================================================

IND_FIXES: dict[str, tuple[float, float]] = {
    # KIND Arrival corner posts
    "DONON": (40.0000, -85.5000),  # NE - from CMH/PIT
    "AMOTT": (39.4000, -86.5000),  # SW - from STL
    "SLINE": (39.7500, -85.2500),  # E - from CMH
    "BRYEN": (40.2500, -86.5000),  # NW - from Chicago

    # RNAV STAR waypoints - DONON arrivals (from northeast)
    "INDEE": (39.9500, -85.5500),
    "FISHH": (39.9000, -85.6000),
    "NOBLS": (39.8500, -85.6500),
    "BRWBG": (39.8000, -85.7000),

    # RNAV STAR waypoints - AMOTT arrivals (from southwest)
    "BLMTN": (39.4500, -86.4500),
    "MTNVL": (39.5000, -86.3500),
    "GRCSV": (39.5500, -86.2500),
    "AVONP": (39.6000, -86.1500),

    # RNAV STAR waypoints - SLINE arrivals (from east)
    "GRFLD": (39.7833, -85.3333),
    "HNCOK": (39.7833, -85.5000),
    "FORTN": (39.7833, -85.6667),
    "LAWRC": (39.7833, -85.8333),

    # RNAV STAR waypoints - BRYEN arrivals (from northwest)
    "KKMMO": (40.2000, -86.4500),
    "CRWFS": (40.1500, -86.3500),
    "CRMLL": (40.1000, -86.2500),
    "ZIONV": (40.0500, -86.1500),

    # SID waypoints - SLINE departure (east)
    "DELPF": (39.8000, -85.8833),
    "SHBYV": (39.8333, -85.7500),
    "ANDRS": (39.8667, -85.6167),
    "MUNCE": (39.9000, -85.4833),

    # SID waypoints - AMOTT departure (southwest)
    "PLNFLD": (39.6833, -86.3500),
    "GRNCL": (39.6333, -86.4500),
    "CRSTR": (39.5833, -86.5500),
    "SPNCR": (39.5333, -86.6500),

    # SID waypoints - DONON departure (northeast)
    "INDPO": (39.8167, -86.0333),
    "CRMLL": (39.8500, -85.9500),
    "NBLSV": (39.8833, -85.8667),
    "NCSTL": (39.9167, -85.7833),

    # SID waypoints - BRYEN departure (northwest)
    "ZIONV": (39.8667, -86.2500),
    "LBANON": (40.0000, -86.4000),
    "FRNKF": (40.1333, -86.5167),
    "LAFYT": (40.2667, -86.6333),

    # Final approach fixes
    "RAIIN": (39.7167, -86.1833),  # ILS RWY 5L
    "WINND": (39.7333, -86.2000),  # ILS RWY 5R
    "NAPLS": (39.7833, -86.3167),  # ILS RWY 23L
    "SPLND": (39.7667, -86.3000),  # ILS RWY 23R

    # Intermediate fixes
    "SPWAY": (39.7833, -86.2500),
    "CARVL": (39.8333, -86.1667),
    "PLNFL": (39.7000, -86.4000),
    "BRDLW": (39.7500, -86.1333),

    # Missed approach points
    "INDHL": (39.8667, -86.4000),  # IND holding
    "FLNKR": (39.9167, -86.3333),  # Alternate holding

    # Eagle Creek (KEYE) fixes
    "EGCRK": (39.8306, -86.2944),
    "PKEYE": (39.8500, -86.2667),
    "EAGLN": (39.8167, -86.3167),

    # Indianapolis Regional/Mt Comfort (KMQJ) fixes
    "MTCMT": (39.8322, -85.8983),
    "MCRNL": (39.8500, -85.8667),
    "GRFRD": (39.8167, -85.9333),

    # Terry Airport (KTYQ) fixes
    "TERYA": (39.8122, -86.1533),
    "TRYWL": (39.8333, -86.1333),
    "TRYSE": (39.7833, -86.1667),

    # Additional enroute fixes
    "COCOS": (39.6667, -86.1000),
    "BATSV": (39.3000, -85.2167),
    "SHLDV": (39.5167, -85.7833),
    "MRTNV": (39.4333, -86.4333),
}


def create_ind_fixes() -> dict[str, Fix]:
    """Create Indianapolis area navigation fixes."""
    fixes = {}
    for identifier, (lat, lon) in IND_FIXES.items():
        # Corner posts and key coordination points are compulsory reporting
        is_compulsory = identifier in {
            "DONON", "AMOTT", "SLINE", "BRYEN",
            "FRAKL"  # Inter-TRACON coordination
        }

        # All Indianapolis area is in Indiana
        state = "IN"

        fixes[identifier] = Fix(
            identifier=identifier,
            position=Position3D(lat, lon, 0),
            fix_type=FixType.RNAV,
            artcc="ZID",  # Indianapolis Center
            is_compulsory_reporting=is_compulsory,
            state=state,
        )
    return fixes


# =============================================================================
# INDIANAPOLIS AREA NAVAIDS
# =============================================================================

IND_NAVAIDS: dict[str, tuple[float, float, float, NavaidType]] = {
    # Primary navaids
    "VHP": (39.7167, -86.2942, 116.3, NavaidType.VOR_DME),   # Indianapolis VOR
    "HUF": (39.4511, -87.3064, 114.4, NavaidType.VORTAC),    # Terre Haute VORTAC
    "SHB": (39.5128, -85.8011, 112.2, NavaidType.VOR_DME),   # Shelbyville VOR

    # Nearby high-altitude navaids
    "MIE": (40.2389, -85.3972, 117.4, NavaidType.VORTAC),    # Muncie VORTAC
    "TTH": (39.4511, -87.3064, 114.4, NavaidType.VORTAC),    # Terre Haute VORTAC
    "BCK": (40.1869, -86.9572, 115.7, NavaidType.VOR_DME),   # Brickyard VOR
    "IRK": (41.0081, -85.2092, 116.9, NavaidType.VORTAC),    # Fort Wayne VORTAC

    # Bloomington area
    "BMG": (39.1325, -86.6167, 113.0, NavaidType.VOR_DME),   # Bloomington VOR

    # ILS/Localizers for KIND
    "IIND": (39.7167, -86.2942, 111.1, NavaidType.ILS),      # ILS RWY 5L
    "IIFL": (39.7167, -86.2942, 109.5, NavaidType.ILS),      # ILS RWY 5R
    "ITRL": (39.7167, -86.2942, 110.7, NavaidType.ILS),      # ILS RWY 23L
    "ITRR": (39.7167, -86.2942, 108.9, NavaidType.ILS),      # ILS RWY 23R

    # NDBs (legacy)
    "IND": (39.7167, -86.2942, 332.0, NavaidType.NDB),       # Indianapolis NDB
    "EYE": (39.8306, -86.2944, 209.0, NavaidType.NDB),       # Eagle Creek NDB
}


def create_ind_navaids() -> dict[str, Navaid]:
    """Create Indianapolis area navigation aids."""
    navaids = {}
    for identifier, (lat, lon, freq, nav_type) in IND_NAVAIDS.items():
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
            artcc="ZID",
            navaid_class=nav_class,
        )
    return navaids


# =============================================================================
# INTER-TRACON COORDINATION FIXES
# =============================================================================

IND_COORDINATION_FIXES: dict[str, tuple[float, float]] = {
    # IND <-> CMH coordination
    "DONON": (40.0000, -85.5000),  # Primary northeast to CMH
    "SLINE": (39.7500, -85.2500),  # Secondary east to CMH

    # IND <-> D21 (Detroit) coordination
    "FRAKL": (41.7500, -83.5000),  # Primary north to Detroit

    # IND <-> Chicago coordination
    "BRYEN": (40.2500, -86.5000),  # Primary northwest

    # IND <-> STL coordination
    "AMOTT": (39.4000, -86.5000),  # Primary southwest to St. Louis
}


def create_ind_coordination_fixes() -> dict[str, Fix]:
    """Create Indianapolis inter-TRACON coordination fixes."""
    fixes = {}
    for identifier, (lat, lon) in IND_COORDINATION_FIXES.items():
        fixes[identifier] = Fix(
            identifier=identifier,
            position=Position3D(lat, lon, 0),
            fix_type=FixType.ARTCC_BDRY,
            artcc="ZID",
            is_compulsory_reporting=True,
            state="IN",
        )
    return fixes
