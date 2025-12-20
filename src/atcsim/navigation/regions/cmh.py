"""
Columbus TRACON (CMH) navigation data.

Includes fixes, navaids, and coordination points for:
- KCMH (John Glenn Columbus International)
- KOSU (Ohio State University)
- KTZR (Bolton Field)
- KLCK (Rickenbacker International)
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
# COLUMBUS AREA FIXES
# =============================================================================

CMH_FIXES: dict[str, tuple[float, float]] = {
    # KCMH Arrival corner posts
    "CLMBS": (40.0833, -82.5000),  # NE - from CLE/PIT
    "BRWNZ": (39.7500, -83.3333),  # SW - from IND/Cincinnati
    "DONON": (40.0000, -82.2500),  # E - from PIT
    "SLINE": (39.6667, -82.5000),  # S - from Cincinnati

    # RNAV STAR waypoints - CLMBS arrivals (from northeast)
    "MRION": (40.0500, -82.5500),
    "DLWRE": (40.0000, -82.6000),
    "WESTV": (39.9500, -82.6500),
    "HILRD": (39.9000, -82.7000),

    # RNAV STAR waypoints - BRWNZ arrivals (from southwest)
    "SPFLD": (39.8000, -83.2500),
    "LONDN": (39.8333, -83.1667),
    "WJFFS": (39.8667, -83.0833),
    "GRVEN": (39.9000, -83.0000),

    # RNAV STAR waypoints - DONON arrivals (from east)
    "NWARK": (40.0333, -82.3500),
    "GRNVL": (40.0167, -82.4500),
    "PATSK": (40.0000, -82.5500),
    "BLKCK": (39.9833, -82.6500),

    # RNAV STAR waypoints - SLINE arrivals (from south)
    "CIRCV": (39.7000, -82.5500),
    "PICWY": (39.7333, -82.6167),
    "ASHVL": (39.7667, -82.6833),
    "GRVCY": (39.8000, -82.7500),

    # SID waypoints - CLMBS departure (northeast)
    "BUCKE": (39.9667, -82.8500),
    "SNDSK": (40.0000, -82.7500),
    "MANSF": (40.0333, -82.6500),
    "ASHTB": (40.0667, -82.5500),

    # SID waypoints - BRWNZ departure (southwest)
    "OSUVL": (39.9333, -82.9667),
    "XENIA": (39.8833, -83.1000),
    "DAYTN": (39.8333, -83.2333),
    "RCHMN": (39.7833, -83.3667),

    # SID waypoints - DONON departure (east)
    "ZINGT": (39.9500, -82.8000),
    "LANCS": (39.9167, -82.6833),
    "HEATH": (39.8833, -82.5667),
    "ZANVL": (39.8500, -82.4500),

    # SID waypoints - SLINE departure (south)
    "GROVE": (39.8500, -82.8833),
    "CIRCL": (39.7833, -82.8333),
    "CHLIC": (39.7167, -82.7833),
    "WVFLY": (39.6500, -82.7333),

    # Final approach fixes
    "GRUMM": (39.9833, -82.8667),  # ILS RWY 28L
    "HYLND": (39.9667, -82.8833),  # ILS RWY 28R
    "TWNCO": (39.9833, -83.0667),  # ILS RWY 10L
    "OHIOP": (39.9667, -83.0500),  # ILS RWY 10R

    # Intermediate fixes
    "WORTHN": (40.0333, -82.9500),
    "UBETZ": (39.9500, -82.9167),
    "REYNL": (39.9167, -82.9833),
    "GAHNA": (40.0000, -82.8333),

    # Missed approach points
    "CMHHL": (40.0667, -82.9833),  # CMH holding
    "OSLHL": (40.0333, -83.0667),  # OSU holding

    # Ohio State University (KOSU) fixes
    "OSUNV": (40.0678, -83.0731),
    "LNEBR": (40.0833, -83.1000),
    "ARENA": (40.0500, -83.0500),

    # Bolton Field (KTZR) fixes
    "BOLTN": (39.9011, -83.1369),
    "GROVE": (39.8833, -83.1500),
    "HILLD": (39.9167, -83.1167),

    # Rickenbacker (KLCK) fixes
    "RICKN": (39.8136, -82.9278),
    "LCKRR": (39.7833, -82.9500),
    "RKBFR": (39.8333, -82.9000),

    # Additional enroute fixes
    "DBLIN": (40.1000, -83.1500),
    "MARYV": (40.2333, -83.3667),
    "PLSSR": (39.9500, -83.4000),
    "PMERY": (39.4500, -82.2500),
}


def create_cmh_fixes() -> dict[str, Fix]:
    """Create Columbus area navigation fixes."""
    fixes = {}
    for identifier, (lat, lon) in CMH_FIXES.items():
        # Corner posts and key coordination points are compulsory reporting
        is_compulsory = identifier in {
            "CLMBS", "BRWNZ", "DONON", "SLINE",
            "BOSCO", "AMOTT"  # Inter-TRACON coordination
        }

        # All Columbus area is in Ohio
        state = "OH"

        fixes[identifier] = Fix(
            identifier=identifier,
            position=Position3D(lat, lon, 0),
            fix_type=FixType.RNAV,
            artcc="ZOB",  # Cleveland Center covers CMH
            is_compulsory_reporting=is_compulsory,
            state=state,
        )
    return fixes


# =============================================================================
# COLUMBUS AREA NAVAIDS
# =============================================================================

CMH_NAVAIDS: dict[str, tuple[float, float, float, NavaidType]] = {
    # Primary navaids
    "CMH": (39.9981, -82.8917, 114.1, NavaidType.VOR_DME),   # Columbus VOR
    "APE": (40.1375, -83.3419, 116.7, NavaidType.VORTAC),    # Appleton VORTAC
    "MFD": (40.8214, -82.5164, 114.6, NavaidType.VORTAC),    # Mansfield VORTAC

    # Nearby high-altitude navaids
    "FBC": (39.0500, -82.7833, 115.0, NavaidType.VOR_DME),   # Falconburg VOR
    "ROD": (40.0500, -84.0667, 112.4, NavaidType.VORTAC),    # Rosewood VORTAC
    "ZZV": (39.9436, -81.8919, 117.0, NavaidType.VORTAC),    # Zanesville VORTAC

    # Dayton area
    "DQN": (39.8997, -84.1906, 113.4, NavaidType.VOR_DME),   # Dayton VOR

    # ILS/Localizers for KCMH
    "ICMH": (39.9981, -82.8917, 111.5, NavaidType.ILS),      # ILS RWY 28L
    "ICMR": (39.9981, -82.8917, 109.9, NavaidType.ILS),      # ILS RWY 28R
    "ITLL": (39.9981, -82.8917, 110.3, NavaidType.ILS),      # ILS RWY 10L
    "ITLR": (39.9981, -82.8917, 108.7, NavaidType.ILS),      # ILS RWY 10R

    # NDBs (legacy)
    "CMH": (39.9981, -82.8917, 251.0, NavaidType.NDB),       # Columbus NDB
    "OSU": (40.0678, -83.0731, 379.0, NavaidType.NDB),       # Ohio State NDB
    "LCK": (39.8136, -82.9278, 230.0, NavaidType.NDB),       # Rickenbacker NDB
}


def create_cmh_navaids() -> dict[str, Navaid]:
    """Create Columbus area navigation aids."""
    navaids = {}
    for identifier, (lat, lon, freq, nav_type) in CMH_NAVAIDS.items():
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

CMH_COORDINATION_FIXES: dict[str, tuple[float, float]] = {
    # CMH <-> PIT coordination
    "CLMBS": (40.0833, -82.5000),  # Primary northeast to PIT
    "DONON": (40.0000, -82.2500),  # Secondary east

    # CMH <-> CLE coordination
    "BOSCO": (41.3500, -82.0833),  # Primary north to CLE
    "BRWNZ": (41.5234, -81.6892),  # Secondary via downtown CLE

    # CMH <-> IND coordination
    "AMOTT": (39.4000, -86.5000),  # Primary west to Indianapolis
    "SLINE": (39.6667, -82.5000),  # Secondary south/west

    # CMH <-> Cincinnati coordination
    "BRWNZ": (39.7500, -83.3333),  # Primary southwest
}


def create_cmh_coordination_fixes() -> dict[str, Fix]:
    """Create Columbus inter-TRACON coordination fixes."""
    fixes = {}
    for identifier, (lat, lon) in CMH_COORDINATION_FIXES.items():
        fixes[identifier] = Fix(
            identifier=identifier,
            position=Position3D(lat, lon, 0),
            fix_type=FixType.ARTCC_BDRY,
            artcc="ZOB",
            is_compulsory_reporting=True,
            state="OH",
        )
    return fixes
