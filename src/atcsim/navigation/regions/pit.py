"""
Pittsburgh TRACON (PIT) navigation data.

Includes fixes, navaids, and coordination points for:
- KPIT (Pittsburgh International)
- KAGC (Allegheny County)
- KBVI (Beaver County)
- KBTP (Butler County/Pittsburgh-Butler Regional)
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
# PITTSBURGH AREA FIXES
# =============================================================================

PIT_FIXES: dict[str, tuple[float, float]] = {
    # KPIT Arrival corner posts
    "KEESR": (40.5500, -79.7500),  # NE - from N90/PHL
    "STUBY": (40.3500, -80.5000),  # SW - from CMH/IND
    "BUNTS": (40.3333, -79.5000),  # SE - from PHL
    "ZAAPA": (40.8833, -80.0000),  # N - from CLE/BUF

    # RNAV STAR waypoints - KEESR arrivals (from east)
    "TRYNA": (40.5333, -79.8333),
    "GRENV": (40.5000, -79.9167),
    "LEMYN": (40.4667, -80.0000),
    "JEANO": (40.4333, -80.0833),

    # RNAV STAR waypoints - STUBY arrivals (from southwest)
    "CLMBS": (40.4000, -80.4500),
    "WSHPA": (40.4333, -80.3833),
    "CRNGE": (40.4500, -80.3167),
    "BURGH": (40.4667, -80.2500),

    # RNAV STAR waypoints - ZAAPA arrivals (from north)
    "MOONY": (40.8000, -80.0500),
    "BEAVR": (40.7333, -80.0833),
    "CORAO": (40.6667, -80.1167),
    "ALQPN": (40.6000, -80.1500),

    # RNAV STAR waypoints - BUNTS arrivals (from southeast)
    "CONLL": (40.3667, -79.5833),
    "GRNSB": (40.3833, -79.6667),
    "MTOLV": (40.4000, -79.7500),
    "SQIRL": (40.4167, -79.8333),

    # SID waypoints - CLMBS departure (southwest)
    "PTSBG": (40.4500, -80.1667),
    "CANNS": (40.4167, -80.3000),
    "BRYNT": (40.3833, -80.4333),
    "ZANVL": (40.3500, -80.5667),

    # SID waypoints - KEESR departure (northeast)
    "ROBNN": (40.4833, -80.0167),
    "NVILL": (40.5167, -79.9167),
    "LATOB": (40.5500, -79.8167),
    "NWKNS": (40.5833, -79.7167),

    # SID waypoints - ZAAPA departure (north)
    "STELN": (40.5333, -80.0500),
    "AMBRG": (40.6000, -80.0333),
    "SHNGO": (40.6667, -80.0167),
    "NECSV": (40.7333, -80.0000),

    # SID waypoints - BUNTS departure (southeast)
    "JPSTR": (40.4333, -79.9500),
    "IRNCT": (40.4000, -79.8500),
    "JHNST": (40.3667, -79.7500),
    "CMBRA": (40.3333, -79.6500),

    # Final approach fixes
    "PITRF": (40.4333, -80.2167),  # ILS RWY 28L
    "PITRR": (40.4500, -80.2333),  # ILS RWY 28R
    "PITLF": (40.4833, -80.1833),  # ILS RWY 28C
    "PYLNN": (40.4333, -80.0833),  # ILS RWY 10L
    "PYRNR": (40.4500, -80.0667),  # ILS RWY 10R
    "PYRCR": (40.4167, -80.1000),  # ILS RWY 10C

    # Intermediate fixes
    "MCKAN": (40.4833, -80.1500),
    "CRFTN": (40.4333, -80.1000),
    "MONRV": (40.4500, -80.2833),
    "BRDWN": (40.5000, -80.1667),

    # Missed approach points
    "PITHL": (40.5500, -80.3000),  # PIT holding
    "MONCR": (40.5000, -80.4000),  # Alternate holding

    # Allegheny County (KAGC) fixes
    "ALLEG": (40.3544, -79.9300),
    "WEXFR": (40.3833, -80.0000),
    "BRNTW": (40.3333, -79.8833),

    # Beaver County (KBVI) fixes
    "BEAVC": (40.7724, -80.3914),
    "CHPWL": (40.8000, -80.3500),
    "RCSTR": (40.7500, -80.4333),

    # Butler County (KBTP) fixes
    "BUTLR": (40.7769, -79.9497),
    "ZELPL": (40.8167, -79.9000),
    "MRSHR": (40.7333, -80.0000),

    # Additional enroute fixes
    "STEUB": (40.3833, -80.6333),
    "WHLNG": (40.1833, -80.7167),
    "UNTWN": (40.0000, -79.7167),
    "GRNBG": (40.3167, -79.5333),
}


def create_pit_fixes() -> dict[str, Fix]:
    """Create Pittsburgh area navigation fixes."""
    fixes = {}
    for identifier, (lat, lon) in PIT_FIXES.items():
        # Corner posts and key coordination points are compulsory reporting
        is_compulsory = identifier in {
            "KEESR", "STUBY", "BUNTS", "ZAAPA",
            "CLMBS", "MOONY"  # Inter-TRACON coordination
        }

        # Determine state based on position
        if lon < -80.5:
            state = "OH"
        elif lat < 39.7:
            state = "WV"
        else:
            state = "PA"

        fixes[identifier] = Fix(
            identifier=identifier,
            position=Position3D(lat, lon, 0),
            fix_type=FixType.RNAV,
            artcc="ZOB",  # Cleveland Center covers PIT
            is_compulsory_reporting=is_compulsory,
            state=state,
        )
    return fixes


# =============================================================================
# PITTSBURGH AREA NAVAIDS
# =============================================================================

PIT_NAVAIDS: dict[str, tuple[float, float, float, NavaidType]] = {
    # Primary navaids
    "PIT": (40.4917, -80.2328, 114.3, NavaidType.VOR_DME),   # Pittsburgh VOR
    "AGC": (40.3544, -79.9300, 111.8, NavaidType.VOR_DME),   # Allegheny County VOR
    "JST": (40.3164, -78.8333, 115.6, NavaidType.VORTAC),    # Johnstown VORTAC

    # Nearby high-altitude navaids
    "EWC": (40.8119, -80.4817, 116.4, NavaidType.VORTAC),    # Ellwood City VORTAC
    "MGW": (39.6428, -79.9161, 114.0, NavaidType.VORTAC),    # Morgantown VORTAC
    "DJB": (39.5000, -80.2167, 113.4, NavaidType.VORTAC),    # Clarksburg VORTAC
    "YNG": (41.2608, -80.6781, 112.7, NavaidType.VORTAC),    # Youngstown VORTAC

    # ILS/Localizers for KPIT
    "IPIT": (40.4917, -80.2328, 109.7, NavaidType.ILS),      # ILS RWY 28L
    "IIPR": (40.4917, -80.2328, 111.1, NavaidType.ILS),      # ILS RWY 28R
    "IIPC": (40.4917, -80.2328, 110.5, NavaidType.ILS),      # ILS RWY 28C
    "ITLF": (40.4917, -80.2328, 108.9, NavaidType.ILS),      # ILS RWY 10L
    "ITRF": (40.4917, -80.2328, 109.3, NavaidType.ILS),      # ILS RWY 10R
    "ITCF": (40.4917, -80.2328, 110.9, NavaidType.ILS),      # ILS RWY 10C

    # NDBs (legacy)
    "PIT": (40.4917, -80.2328, 365.0, NavaidType.NDB),       # Pittsburgh NDB
    "AGC": (40.3544, -79.9300, 341.0, NavaidType.NDB),       # Allegheny NDB
}


def create_pit_navaids() -> dict[str, Navaid]:
    """Create Pittsburgh area navigation aids."""
    navaids = {}
    for identifier, (lat, lon, freq, nav_type) in PIT_NAVAIDS.items():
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

PIT_COORDINATION_FIXES: dict[str, tuple[float, float]] = {
    # PIT <-> PHL coordination
    "KEESR": (40.5500, -79.7500),  # Primary eastbound to PHL
    "BUNTS": (40.3333, -79.5000),  # Secondary to PHL/ZDC

    # PIT <-> CLE coordination
    "ZAAPA": (40.8833, -80.0000),  # Primary north to CLE
    "MOONY": (40.8000, -80.0500),  # Secondary north

    # PIT <-> CMH coordination
    "STUBY": (40.3500, -80.5000),  # Primary southwest to CMH
    "CLMBS": (40.4000, -80.4500),  # Secondary to CMH

    # PIT <-> N90 coordination (via ZNY)
    "JHNST": (40.3667, -79.7500),  # Through Johnstown corridor
}


def create_pit_coordination_fixes() -> dict[str, Fix]:
    """Create Pittsburgh inter-TRACON coordination fixes."""
    fixes = {}
    for identifier, (lat, lon) in PIT_COORDINATION_FIXES.items():
        fixes[identifier] = Fix(
            identifier=identifier,
            position=Position3D(lat, lon, 0),
            fix_type=FixType.ARTCC_BDRY,
            artcc="ZOB",
            is_compulsory_reporting=True,
            state="PA",
        )
    return fixes
