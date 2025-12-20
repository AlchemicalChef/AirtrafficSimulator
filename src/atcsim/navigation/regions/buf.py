"""
Buffalo TRACON (BUF) navigation data.

Includes fixes, navaids, and coordination points for:
- KBUF (Buffalo Niagara International)
- KIAG (Niagara Falls International)
- KGVQ (Genesee County)
- KROC (Greater Rochester International)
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
# BUFFALO AREA FIXES
# =============================================================================

BUF_FIXES: dict[str, tuple[float, float]] = {
    # KBUF Arrival corner posts
    "DUNKS": (43.0000, -78.5000),  # NE - from Toronto/Syracuse
    "RAYNR": (42.6000, -79.3000),  # SW - from CLE
    "STENT": (43.2000, -77.5000),  # E - from N90/Syracuse
    "LENDY": (42.5000, -78.0000),  # S - from N90

    # RNAV STAR waypoints - DUNKS arrivals (from northeast)
    "LOCKS": (42.9500, -78.5500),
    "NGARA": (42.9000, -78.6000),
    "AMHST": (42.8500, -78.6500),
    "TONWD": (42.8000, -78.7000),

    # RNAV STAR waypoints - RAYNR arrivals (from southwest)
    "FREDN": (42.6500, -79.2500),
    "DUNKK": (42.7000, -79.1500),
    "SILVR": (42.7500, -79.0500),
    "EDEN": (42.8000, -78.9500),

    # RNAV STAR waypoints - STENT arrivals (from east)
    "RCHST": (43.1667, -77.6000),
    "BTVIA": (43.0833, -77.8500),
    "ALXND": (43.0000, -78.1000),
    "ATRCA": (42.9167, -78.3500),

    # RNAV STAR waypoints - LENDY arrivals (from south)
    "OLEAN": (42.5500, -78.1000),
    "ARKPT": (42.6000, -78.3000),
    "MACHK": (42.6500, -78.5000),
    "LANCS": (42.7000, -78.7000),

    # SID waypoints - DUNKS departure (northeast)
    "CHEKW": (42.9167, -78.7333),
    "LEWST": (43.0000, -79.0000),
    "YGSTN": (43.0833, -79.1000),
    "NIGRA": (43.1667, -79.0500),

    # SID waypoints - RAYNR departure (southwest)
    "HAMRG": (42.7167, -78.8333),
    "ORCHA": (42.6500, -78.9500),
    "WSTFD": (42.5833, -79.0667),
    "FREDNA": (42.5167, -79.1833),

    # SID waypoints - STENT departure (east)
    "DEPEW": (42.9000, -78.6833),
    "BTVIAN": (42.9333, -78.4167),
    "LEROY": (42.9667, -78.1500),
    "CALDN": (43.0000, -77.8833),

    # SID waypoints - LENDY departure (south)
    "EBENY": (42.7500, -78.6500),
    "SPRNG": (42.6833, -78.5833),
    "CATAR": (42.6167, -78.5167),
    "ALLEGN": (42.5500, -78.4500),

    # Final approach fixes
    "BUFAL": (42.9333, -78.7333),  # ILS RWY 23
    "KENMO": (42.9167, -78.7500),  # ILS RWY 32
    "BUFRL": (42.9500, -78.6667),  # ILS RWY 5
    "BUFNW": (42.9833, -78.7167),  # ILS RWY 14

    # Intermediate fixes
    "WILLM": (42.9000, -78.8000),
    "CHKTW": (42.8667, -78.7667),
    "AERON": (42.9167, -78.6333),
    "GRDNI": (42.9833, -78.6833),

    # Missed approach points
    "BUFHL": (43.0333, -78.8500),  # BUF holding
    "NBFHL": (43.0667, -78.7500),  # North BUF holding

    # Niagara Falls (KIAG) fixes
    "NIAGR": (43.1072, -78.9461),
    "FALLS": (43.1333, -78.9167),
    "LEWPT": (43.0833, -78.9833),

    # Genesee County (KGVQ) fixes
    "GENEE": (43.0322, -78.1675),
    "BATVA": (43.0167, -78.2000),
    "LEROP": (42.9833, -78.1333),

    # Rochester (KROC) fixes
    "RCHTR": (43.1189, -77.6724),
    "GRCPT": (43.1500, -77.6333),
    "WEBST": (43.1667, -77.4500),
    "HENRT": (43.0833, -77.7333),
    "GRECE": (43.2000, -77.7000),

    # Rochester approach fixes
    "ROCNW": (43.1833, -77.7500),  # ILS RWY 28
    "ROCSE": (43.0833, -77.6000),  # ILS RWY 4
    "ROCNE": (43.1667, -77.5667),  # ILS RWY 10

    # Additional enroute fixes
    "ELMRA": (42.1000, -76.9000),
    "CORNG": (42.1500, -77.0833),
    "SYRCS": (43.1167, -76.1167),
    "AUBUR": (42.9333, -76.5667),
}


def create_buf_fixes() -> dict[str, Fix]:
    """Create Buffalo area navigation fixes."""
    fixes = {}
    for identifier, (lat, lon) in BUF_FIXES.items():
        # Corner posts and key coordination points are compulsory reporting
        is_compulsory = identifier in {
            "DUNKS", "RAYNR", "STENT", "LENDY",
            "NIGRA", "RCHST"  # Inter-TRACON coordination
        }

        # Determine state/province based on position
        if lat > 43.0 and lon > -79.0:
            state = "ON"  # Ontario, Canada
        else:
            state = "NY"

        fixes[identifier] = Fix(
            identifier=identifier,
            position=Position3D(lat, lon, 0),
            fix_type=FixType.RNAV,
            artcc="ZOB" if lon < -78.0 else "ZBW",  # Cleveland or Boston Center
            is_compulsory_reporting=is_compulsory,
            state=state,
        )
    return fixes


# =============================================================================
# BUFFALO AREA NAVAIDS
# =============================================================================

BUF_NAVAIDS: dict[str, tuple[float, float, float, NavaidType]] = {
    # Primary navaids
    "BUF": (42.9406, -78.7319, 116.4, NavaidType.VOR_DME),   # Buffalo VOR
    "GEE": (43.0267, -78.1672, 108.2, NavaidType.VOR_DME),   # Genesee VOR
    "ROC": (43.1189, -77.6724, 110.0, NavaidType.VORTAC),    # Rochester VORTAC
    "IAG": (43.1072, -78.9461, 111.2, NavaidType.VOR_DME),   # Niagara Falls VOR

    # Nearby high-altitude navaids
    "SYR": (43.1608, -76.1994, 117.0, NavaidType.VORTAC),    # Syracuse VORTAC
    "ERI": (42.0833, -80.1767, 114.0, NavaidType.VORTAC),    # Erie VORTAC
    "YYZ": (43.6772, -79.6306, 117.9, NavaidType.VOR_DME),   # Toronto VOR
    "JHW": (42.1528, -79.2581, 115.6, NavaidType.VORTAC),    # Jamestown VORTAC

    # ILS/Localizers for KBUF
    "IBUF": (42.9406, -78.7319, 111.5, NavaidType.ILS),      # ILS RWY 23
    "IBFL": (42.9406, -78.7319, 109.9, NavaidType.ILS),      # ILS RWY 32
    "IBFR": (42.9406, -78.7319, 110.7, NavaidType.ILS),      # ILS RWY 5
    "IBFN": (42.9406, -78.7319, 108.5, NavaidType.ILS),      # ILS RWY 14

    # ILS/Localizers for KROC
    "IROC": (43.1189, -77.6724, 111.1, NavaidType.ILS),      # ILS RWY 28
    "IROL": (43.1189, -77.6724, 109.7, NavaidType.ILS),      # ILS RWY 4
    "IROR": (43.1189, -77.6724, 110.3, NavaidType.ILS),      # ILS RWY 10

    # NDBs (legacy)
    "BUF": (42.9406, -78.7319, 359.0, NavaidType.NDB),       # Buffalo NDB
    "ROC": (43.1189, -77.6724, 245.0, NavaidType.NDB),       # Rochester NDB
    "IAG": (43.1072, -78.9461, 407.0, NavaidType.NDB),       # Niagara Falls NDB
}


def create_buf_navaids() -> dict[str, Navaid]:
    """Create Buffalo area navigation aids."""
    navaids = {}
    for identifier, (lat, lon, freq, nav_type) in BUF_NAVAIDS.items():
        # Determine navaid class
        if nav_type in (NavaidType.VOR, NavaidType.VORTAC, NavaidType.VOR_DME):
            nav_class = NavaidClass.HIGH
        else:
            nav_class = NavaidClass.TERMINAL

        # Determine ARTCC
        if lon < -78.0:
            artcc = "ZOB"
        else:
            artcc = "ZBW"

        navaids[identifier] = Navaid(
            identifier=identifier,
            name=identifier,
            navaid_type=nav_type,
            position=Position3D(lat, lon, 0),
            frequency=freq,
            artcc=artcc,
            navaid_class=nav_class,
        )
    return navaids


# =============================================================================
# INTER-TRACON COORDINATION FIXES
# =============================================================================

BUF_COORDINATION_FIXES: dict[str, tuple[float, float]] = {
    # BUF <-> CLE coordination
    "DUNKS": (43.0000, -78.5000),  # Primary southwest to CLE
    "RAYNR": (42.6000, -79.3000),  # Secondary southwest

    # BUF <-> N90 coordination
    "STENT": (43.2000, -77.5000),  # Primary east to N90/Syracuse
    "LENDY": (42.5000, -78.0000),  # Secondary southeast

    # BUF <-> Toronto coordination
    "NIGRA": (43.1667, -79.0500),  # Primary north to Toronto

    # BUF <-> Syracuse coordination
    "RCHST": (43.1667, -77.6000),  # Via Rochester
}


def create_buf_coordination_fixes() -> dict[str, Fix]:
    """Create Buffalo inter-TRACON coordination fixes."""
    fixes = {}
    for identifier, (lat, lon) in BUF_COORDINATION_FIXES.items():
        fixes[identifier] = Fix(
            identifier=identifier,
            position=Position3D(lat, lon, 0),
            fix_type=FixType.ARTCC_BDRY,
            artcc="ZOB",
            is_compulsory_reporting=True,
            state="NY",
        )
    return fixes
