"""
Navigation database management.

Provides a central repository for all navigation data including
fixes, navaids, airways, and procedures.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable, Optional

from atcsim.entities.aircraft import Position3D
from atcsim.navigation.waypoint import (
    Fix,
    Navaid,
    Airway,
    AirwaySegment,
    AirwayType,
    create_nyc_fixes,
    create_nyc_navaids,
)
from atcsim.navigation.procedures import (
    Procedure,
    SID,
    STAR,
    Approach,
    ProcedureType,
    create_jfk_sids,
    create_jfk_stars,
    create_jfk_approaches,
    create_ewr_sids,
    create_ewr_stars,
    create_ewr_approaches,
    create_lga_sids,
    create_lga_stars,
    create_lga_approaches,
    create_teb_sids,
    create_teb_stars,
    create_teb_approaches,
    create_hpn_sids,
    create_hpn_stars,
    create_hpn_approaches,
    create_frg_sids,
    create_frg_stars,
    create_frg_approaches,
    create_cdw_sids,
    create_cdw_stars,
    create_cdw_approaches,
    # Midwest airports
    create_cle_sids,
    create_cle_stars,
    create_cle_approaches,
    create_dtw_sids,
    create_dtw_stars,
    create_dtw_approaches,
    create_pit_sids,
    create_pit_stars,
    create_pit_approaches,
    create_ind_sids,
    create_ind_stars,
    create_ind_approaches,
    create_cmh_sids,
    create_cmh_stars,
    create_cmh_approaches,
    create_buf_sids,
    create_buf_stars,
    create_buf_approaches,
)
from atcsim.navigation.regions import (
    create_cle_fixes,
    create_cle_navaids,
    create_dtw_fixes,
    create_dtw_navaids,
    create_pit_fixes,
    create_pit_navaids,
    create_ind_fixes,
    create_ind_navaids,
    create_cmh_fixes,
    create_cmh_navaids,
    create_buf_fixes,
    create_buf_navaids,
)


logger = logging.getLogger(__name__)


@dataclass
class NavDatabaseStats:
    """Statistics about the navigation database."""

    fix_count: int = 0
    navaid_count: int = 0
    airway_count: int = 0
    sid_count: int = 0
    star_count: int = 0
    approach_count: int = 0


@dataclass
class RouteSegment:
    """A segment of a route between two points."""

    from_point: str  # Fix or navaid identifier
    to_point: str
    via: Optional[str] = None  # Airway identifier if applicable
    distance_nm: float = 0.0
    course_magnetic: float = 0.0


class NavigationDatabase:
    """
    Central navigation database.

    Manages all navigation data and provides lookup and search functions.
    Supports loading data from various sources (NASR, CIFP, etc.).

    Example:
        navdb = NavigationDatabase()
        navdb.load_default_data()

        # Find a fix
        merit = navdb.get_fix("MERIT")

        # Get all SIDs for an airport
        jfk_sids = navdb.get_sids_for_airport("KJFK")

        # Find route between two points
        route = navdb.find_route("JFK", "MERIT")
    """

    def __init__(self):
        """Initialize empty navigation database."""
        # Core navigation data
        self._fixes: dict[str, Fix] = {}
        self._navaids: dict[str, Navaid] = {}
        self._airways: dict[str, Airway] = {}

        # Procedures by airport
        self._sids: dict[str, dict[str, SID]] = {}  # airport -> {id -> SID}
        self._stars: dict[str, dict[str, STAR]] = {}  # airport -> {id -> STAR}
        self._approaches: dict[str, dict[str, Approach]] = {}  # airport -> {id -> Approach}

        # Spatial index for nearby searches (simplified)
        self._fix_by_position: list[tuple[float, float, str]] = []  # (lat, lon, id)

        # Effective date
        self._effective_date: Optional[str] = None
        self._cycle: Optional[str] = None

    @property
    def stats(self) -> NavDatabaseStats:
        """Get database statistics."""
        return NavDatabaseStats(
            fix_count=len(self._fixes),
            navaid_count=len(self._navaids),
            airway_count=len(self._airways),
            sid_count=sum(len(sids) for sids in self._sids.values()),
            star_count=sum(len(stars) for stars in self._stars.values()),
            approach_count=sum(len(apps) for apps in self._approaches.values()),
        )

    def load_default_data(self) -> None:
        """Load default NYC metro navigation data."""
        logger.info("Loading default NYC metro navigation data")

        # Load fixes
        for fix in create_nyc_fixes().values():
            self.add_fix(fix)

        # Load navaids
        for navaid in create_nyc_navaids().values():
            self.add_navaid(navaid)

        # Load JFK procedures
        for sid in create_jfk_sids().values():
            self.add_sid(sid)

        for star in create_jfk_stars().values():
            self.add_star(star)

        for approach in create_jfk_approaches().values():
            self.add_approach(approach)

        # Load EWR procedures
        for sid in create_ewr_sids().values():
            self.add_sid(sid)

        for star in create_ewr_stars().values():
            self.add_star(star)

        for approach in create_ewr_approaches().values():
            self.add_approach(approach)

        # Load LGA procedures
        for sid in create_lga_sids().values():
            self.add_sid(sid)

        for star in create_lga_stars().values():
            self.add_star(star)

        for approach in create_lga_approaches().values():
            self.add_approach(approach)

        # Load TEB procedures (General Aviation / Business Aviation)
        for sid in create_teb_sids().values():
            self.add_sid(sid)

        for star in create_teb_stars().values():
            self.add_star(star)

        for approach in create_teb_approaches().values():
            self.add_approach(approach)

        # Load HPN procedures (Westchester County - Corporate Aviation)
        for sid in create_hpn_sids().values():
            self.add_sid(sid)

        for star in create_hpn_stars().values():
            self.add_star(star)

        for approach in create_hpn_approaches().values():
            self.add_approach(approach)

        # Load FRG procedures (Republic Airport - GA/Flight Training)
        for sid in create_frg_sids().values():
            self.add_sid(sid)

        for star in create_frg_stars().values():
            self.add_star(star)

        for approach in create_frg_approaches().values():
            self.add_approach(approach)

        # Load CDW procedures (Essex County/Caldwell - GA)
        for sid in create_cdw_sids().values():
            self.add_sid(sid)

        for star in create_cdw_stars().values():
            self.add_star(star)

        for approach in create_cdw_approaches().values():
            self.add_approach(approach)

        # =====================================================================
        # Midwest Region Data
        # =====================================================================

        # Load Cleveland region navigation data
        for fix in create_cle_fixes().values():
            self.add_fix(fix)
        for navaid in create_cle_navaids().values():
            self.add_navaid(navaid)

        # Load Detroit region navigation data
        for fix in create_dtw_fixes().values():
            self.add_fix(fix)
        for navaid in create_dtw_navaids().values():
            self.add_navaid(navaid)

        # Load Pittsburgh region navigation data
        for fix in create_pit_fixes().values():
            self.add_fix(fix)
        for navaid in create_pit_navaids().values():
            self.add_navaid(navaid)

        # Load Indianapolis region navigation data
        for fix in create_ind_fixes().values():
            self.add_fix(fix)
        for navaid in create_ind_navaids().values():
            self.add_navaid(navaid)

        # Load Columbus region navigation data
        for fix in create_cmh_fixes().values():
            self.add_fix(fix)
        for navaid in create_cmh_navaids().values():
            self.add_navaid(navaid)

        # Load Buffalo region navigation data
        for fix in create_buf_fixes().values():
            self.add_fix(fix)
        for navaid in create_buf_navaids().values():
            self.add_navaid(navaid)

        # Load CLE procedures (Cleveland Hopkins)
        for sid in create_cle_sids().values():
            self.add_sid(sid)
        for star in create_cle_stars().values():
            self.add_star(star)
        for approach in create_cle_approaches().values():
            self.add_approach(approach)

        # Load DTW procedures (Detroit Metro)
        for sid in create_dtw_sids().values():
            self.add_sid(sid)
        for star in create_dtw_stars().values():
            self.add_star(star)
        for approach in create_dtw_approaches().values():
            self.add_approach(approach)

        # Load PIT procedures (Pittsburgh Intl)
        for sid in create_pit_sids().values():
            self.add_sid(sid)
        for star in create_pit_stars().values():
            self.add_star(star)
        for approach in create_pit_approaches().values():
            self.add_approach(approach)

        # Load IND procedures (Indianapolis Intl)
        for sid in create_ind_sids().values():
            self.add_sid(sid)
        for star in create_ind_stars().values():
            self.add_star(star)
        for approach in create_ind_approaches().values():
            self.add_approach(approach)

        # Load CMH procedures (John Glenn Columbus)
        for sid in create_cmh_sids().values():
            self.add_sid(sid)
        for star in create_cmh_stars().values():
            self.add_star(star)
        for approach in create_cmh_approaches().values():
            self.add_approach(approach)

        # Load BUF procedures (Buffalo Niagara)
        for sid in create_buf_sids().values():
            self.add_sid(sid)
        for star in create_buf_stars().values():
            self.add_star(star)
        for approach in create_buf_approaches().values():
            self.add_approach(approach)

        # Create some sample airways
        self._create_sample_airways()

        stats = self.stats
        logger.info(
            f"Loaded: {stats.fix_count} fixes, {stats.navaid_count} navaids, "
            f"{stats.airway_count} airways, {stats.sid_count} SIDs, "
            f"{stats.star_count} STARs, {stats.approach_count} approaches"
        )

    def _create_sample_airways(self) -> None:
        """Create sample airways for demonstration."""
        # J80 - Major jet route through NYC area
        j80 = Airway(
            identifier="J80",
            airway_type=AirwayType.JET,
            base_altitude=18000,
            top_altitude=45000,
            fixes=["COATE", "LENDY", "JFK", "MERIT", "CCC"],
            segments=[
                AirwaySegment(
                    from_fix="COATE",
                    to_fix="LENDY",
                    minimum_enroute_altitude=19000,
                    distance_nm=25.0,
                    course_magnetic=135.0,
                ),
                AirwaySegment(
                    from_fix="LENDY",
                    to_fix="JFK",
                    minimum_enroute_altitude=18000,
                    distance_nm=18.0,
                    course_magnetic=180.0,
                ),
                AirwaySegment(
                    from_fix="JFK",
                    to_fix="MERIT",
                    minimum_enroute_altitude=18000,
                    distance_nm=22.0,
                    course_magnetic=95.0,
                ),
                AirwaySegment(
                    from_fix="MERIT",
                    to_fix="CCC",
                    minimum_enroute_altitude=18000,
                    distance_nm=35.0,
                    course_magnetic=65.0,
                ),
            ],
        )
        self.add_airway(j80)

        # V16 - Victor airway
        v16 = Airway(
            identifier="V16",
            airway_type=AirwayType.VICTOR,
            base_altitude=3000,
            top_altitude=17999,
            fixes=["EWR", "COL", "SBJ"],
            segments=[
                AirwaySegment(
                    from_fix="EWR",
                    to_fix="COL",
                    minimum_enroute_altitude=3000,
                    distance_nm=20.0,
                    course_magnetic=210.0,
                ),
                AirwaySegment(
                    from_fix="COL",
                    to_fix="SBJ",
                    minimum_enroute_altitude=3000,
                    distance_nm=15.0,
                    course_magnetic=280.0,
                ),
            ],
        )
        self.add_airway(v16)

    # ==================== Add/Remove Methods ====================

    def add_fix(self, fix: Fix) -> None:
        """Add a fix to the database."""
        self._fixes[fix.identifier] = fix
        self._fix_by_position.append(
            (fix.position.latitude, fix.position.longitude, fix.identifier)
        )

    def add_navaid(self, navaid: Navaid) -> None:
        """Add a navaid to the database."""
        self._navaids[navaid.identifier] = navaid

    def add_airway(self, airway: Airway) -> None:
        """Add an airway to the database."""
        self._airways[airway.identifier] = airway
        # Update fix airway references
        for fix_id in airway.fixes:
            if fix_id in self._fixes:
                self._fixes[fix_id].on_airways.append(airway.identifier)

    def add_sid(self, sid: SID) -> None:
        """Add a SID to the database."""
        if sid.airport_icao not in self._sids:
            self._sids[sid.airport_icao] = {}
        self._sids[sid.airport_icao][sid.identifier] = sid

    def add_star(self, star: STAR) -> None:
        """Add a STAR to the database."""
        if star.airport_icao not in self._stars:
            self._stars[star.airport_icao] = {}
        self._stars[star.airport_icao][star.identifier] = star

    def add_approach(self, approach: Approach) -> None:
        """Add an approach to the database."""
        if approach.airport_icao not in self._approaches:
            self._approaches[approach.airport_icao] = {}
        self._approaches[approach.airport_icao][approach.identifier] = approach

    # ==================== Lookup Methods ====================

    def get_fix(self, identifier: str) -> Optional[Fix]:
        """Get a fix by identifier."""
        return self._fixes.get(identifier.upper())

    def get_navaid(self, identifier: str) -> Optional[Navaid]:
        """Get a navaid by identifier."""
        return self._navaids.get(identifier.upper())

    def get_airway(self, identifier: str) -> Optional[Airway]:
        """Get an airway by identifier."""
        return self._airways.get(identifier.upper())

    def get_point(self, identifier: str) -> Optional[Position3D]:
        """
        Get position of any navigation point (fix, navaid, or airport).

        This is a convenience method that searches all point types.
        """
        identifier = identifier.upper()

        # Try fix first
        fix = self._fixes.get(identifier)
        if fix:
            return fix.position

        # Try navaid
        navaid = self._navaids.get(identifier)
        if navaid:
            return navaid.position

        return None

    def get_sid(self, airport: str, identifier: str) -> Optional[SID]:
        """Get a SID by airport and identifier."""
        airport_sids = self._sids.get(airport.upper())
        if airport_sids:
            return airport_sids.get(identifier.upper())
        return None

    def get_star(self, airport: str, identifier: str) -> Optional[STAR]:
        """Get a STAR by airport and identifier."""
        airport_stars = self._stars.get(airport.upper())
        if airport_stars:
            return airport_stars.get(identifier.upper())
        return None

    def get_approach(self, airport: str, identifier: str) -> Optional[Approach]:
        """Get an approach by airport and identifier."""
        airport_approaches = self._approaches.get(airport.upper())
        if airport_approaches:
            return airport_approaches.get(identifier.upper())
        return None

    # ==================== Search Methods ====================

    def get_sids_for_airport(self, airport: str) -> list[SID]:
        """Get all SIDs for an airport."""
        airport_sids = self._sids.get(airport.upper(), {})
        return list(airport_sids.values())

    def get_stars_for_airport(self, airport: str) -> list[STAR]:
        """Get all STARs for an airport."""
        airport_stars = self._stars.get(airport.upper(), {})
        return list(airport_stars.values())

    def get_approaches_for_airport(self, airport: str) -> list[Approach]:
        """Get all approaches for an airport."""
        airport_approaches = self._approaches.get(airport.upper(), {})
        return list(airport_approaches.values())

    def get_approaches_for_runway(self, airport: str, runway: str) -> list[Approach]:
        """Get all approaches for a specific runway."""
        approaches = self.get_approaches_for_airport(airport)
        return [a for a in approaches if a.runway == runway.upper()]

    def find_fixes_near(
        self, position: Position3D, radius_nm: float
    ) -> list[tuple[Fix, float]]:
        """
        Find all fixes within a radius of a position.

        Returns list of (fix, distance) tuples sorted by distance.
        """
        results = []

        for fix in self._fixes.values():
            distance = position.distance_to(fix.position)
            if distance <= radius_nm:
                results.append((fix, distance))

        results.sort(key=lambda x: x[1])
        return results

    def find_navaids_near(
        self, position: Position3D, radius_nm: float
    ) -> list[tuple[Navaid, float]]:
        """
        Find all navaids within a radius of a position.

        Returns list of (navaid, distance) tuples sorted by distance.
        """
        results = []

        for navaid in self._navaids.values():
            distance = position.distance_to(navaid.position)
            if distance <= radius_nm:
                results.append((navaid, distance))

        results.sort(key=lambda x: x[1])
        return results

    def find_airways_through_fix(self, fix_id: str) -> list[Airway]:
        """Find all airways that pass through a fix."""
        fix = self._fixes.get(fix_id.upper())
        if fix and fix.on_airways:
            return [self._airways[aw_id] for aw_id in fix.on_airways if aw_id in self._airways]
        return []

    def search_fixes(
        self, pattern: str, limit: int = 20
    ) -> list[Fix]:
        """
        Search for fixes by identifier pattern.

        Supports prefix matching (e.g., "MER" matches "MERIT").
        """
        pattern = pattern.upper()
        matches = []

        for fix_id, fix in self._fixes.items():
            if fix_id.startswith(pattern):
                matches.append(fix)
                if len(matches) >= limit:
                    break

        return matches

    # ==================== Route Building Methods ====================

    def find_route_direct(
        self, from_point: str, to_point: str
    ) -> Optional[RouteSegment]:
        """
        Create a direct route segment between two points.
        """
        from_pos = self.get_point(from_point)
        to_pos = self.get_point(to_point)

        if not from_pos or not to_pos:
            return None

        distance = from_pos.distance_to(to_pos)
        course = from_pos.bearing_to(to_pos)

        return RouteSegment(
            from_point=from_point.upper(),
            to_point=to_point.upper(),
            distance_nm=distance,
            course_magnetic=course,
        )

    def find_route_via_airway(
        self, from_point: str, to_point: str, airway: str
    ) -> list[RouteSegment]:
        """
        Find route between two points along an airway.

        Returns list of segments if both points are on the airway,
        empty list otherwise.
        """
        aw = self.get_airway(airway)
        if not aw:
            return []

        from_point = from_point.upper()
        to_point = to_point.upper()

        if not aw.contains_fix(from_point) or not aw.contains_fix(to_point):
            return []

        # Get fixes in order
        route_fixes = aw.get_fixes_between(from_point, to_point)
        if len(route_fixes) < 2:
            return []

        segments = []
        for i in range(len(route_fixes) - 1):
            seg = self.find_route_direct(route_fixes[i], route_fixes[i + 1])
            if seg:
                seg.via = airway.upper()
                segments.append(seg)

        return segments

    def expand_route_string(self, route_string: str) -> list[RouteSegment]:
        """
        Expand a route string into route segments.

        Route string format: "FIX1 AIRWAY FIX2 FIX3 AIRWAY2 FIX4"
        Example: "MERIT J80 CCC DIRECT BOS"

        Returns list of RouteSegments.
        """
        parts = route_string.upper().split()
        segments = []

        if len(parts) < 2:
            return segments

        i = 0
        while i < len(parts) - 1:
            current = parts[i]
            next_part = parts[i + 1]

            # Check if next part is an airway
            if self.get_airway(next_part):
                if i + 2 < len(parts):
                    # Airway route
                    to_fix = parts[i + 2]
                    airway_segs = self.find_route_via_airway(current, to_fix, next_part)
                    segments.extend(airway_segs)
                    i += 2
                else:
                    break
            elif next_part == "DIRECT" or next_part == "DCT":
                # Direct route to next fix
                if i + 2 < len(parts):
                    seg = self.find_route_direct(current, parts[i + 2])
                    if seg:
                        segments.append(seg)
                    i += 2
                else:
                    break
            else:
                # Assume direct to next fix
                seg = self.find_route_direct(current, next_part)
                if seg:
                    segments.append(seg)
                i += 1

        return segments

    def __repr__(self) -> str:
        stats = self.stats
        return (
            f"NavigationDatabase(fixes={stats.fix_count}, "
            f"navaids={stats.navaid_count}, airways={stats.airway_count}, "
            f"sids={stats.sid_count}, stars={stats.star_count}, "
            f"approaches={stats.approach_count})"
        )
