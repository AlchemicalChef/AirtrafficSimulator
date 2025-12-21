"""Terrain-aware VHF propagation analysis for aviation communications.

Models radio wave propagation between aircraft and ground facilities,
accounting for terrain obstruction, line-of-sight calculations, radio
horizon, and atmospheric effects.

VHF radio propagation in aviation is primarily line-of-sight (LOS),
meaning signals travel in straight lines and are blocked by terrain,
the Earth's curvature, and physical obstacles.

Key propagation factors:
- Radio horizon: ~1.23 * sqrt(alt_ft) nautical miles
- Terrain obstruction: Mountains, buildings blocking LOS path
- Free space path loss: Increases with distance and frequency
- Fresnel zone clearance: Required for reliable signal propagation
- Multipath fading: Signal reflections causing interference
- Atmospheric refraction: Slight bending of radio waves

References:
    - ITU-R P.525 - Calculation of free-space attenuation
    - ITU-R P.526 - Propagation by diffraction
    - ICAO EUR DOC 011 - VHF Propagation
    - RTCA DO-186B - Minimum Operational Performance Standards for VHF
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional, Protocol, Callable
import math


class PropagationIssue(Enum):
    """Types of propagation path problems."""

    NONE = "none"  # Clear LOS
    TERRAIN_BLOCK = "terrain_block"  # Mountain/hill blocking LOS
    BELOW_HORIZON = "below_horizon"  # Aircraft below radio horizon
    MULTIPATH = "multipath"  # Multiple signal paths causing fading
    ATMOSPHERIC = "atmospheric"  # Atmospheric ducting/refraction
    FRESNEL_INTRUSION = "fresnel"  # Obstacle in Fresnel zone
    BUILDING_BLOCK = "building"  # Urban structures blocking signal


class PropagationQuality(Enum):
    """Overall propagation path quality."""

    EXCELLENT = "excellent"  # Clear LOS, full Fresnel clearance
    GOOD = "good"  # Minor Fresnel intrusion, reliable
    MARGINAL = "marginal"  # Partial obstruction, intermittent
    POOR = "poor"  # Significant obstruction, unreliable
    BLOCKED = "blocked"  # Complete terrain/horizon blockage


@dataclass
class PropagationPath:
    """Propagation path analysis between aircraft and facility.

    Attributes:
        aircraft_lat: Aircraft latitude
        aircraft_lon: Aircraft longitude
        aircraft_alt_ft: Aircraft altitude MSL in feet
        facility_lat: Ground facility latitude
        facility_lon: Ground facility longitude
        facility_alt_ft: Facility antenna altitude MSL in feet
        distance_nm: Slant range distance in nautical miles
        terrain_clearance_ft: Minimum terrain clearance along path
        los_available: Whether line-of-sight exists
        fresnel_clearance_pct: Fresnel zone clearance percentage (100=full)
        signal_loss_db: Total signal attenuation in dB
        free_space_loss_db: Free space path loss component
        diffraction_loss_db: Knife-edge diffraction loss (if applicable)
        multipath_factor: Multipath fading factor (0-1, 1=no fading)
        issues: List of propagation issues detected
        quality: Overall propagation quality assessment
        analysis_time: When analysis was performed
    """

    aircraft_lat: float
    aircraft_lon: float
    aircraft_alt_ft: float
    facility_lat: float
    facility_lon: float
    facility_alt_ft: float = 100.0

    # Calculated results
    distance_nm: float = 0.0
    terrain_clearance_ft: float = 0.0
    los_available: bool = True
    fresnel_clearance_pct: float = 100.0
    signal_loss_db: float = 0.0
    free_space_loss_db: float = 0.0
    diffraction_loss_db: float = 0.0
    multipath_factor: float = 1.0
    issues: list[PropagationIssue] = field(default_factory=list)
    quality: PropagationQuality = PropagationQuality.EXCELLENT
    analysis_time: datetime = field(default_factory=datetime.now)

    # Terrain profile info (if available)
    peak_terrain_ft: float = 0.0
    peak_terrain_distance_nm: float = 0.0

    @property
    def effective_signal_strength_pct(self) -> float:
        """Calculate effective signal strength as percentage.

        Returns:
            Signal strength 0-100%
        """
        if not self.los_available:
            return 0.0

        # Convert dB loss to linear scale
        # Reference: nominal good signal at -85 dBm, fade to -110 dBm
        # Simplified: 0 dB loss = 100%, every 3 dB = half power
        linear_factor = 10 ** (-self.signal_loss_db / 30.0)
        return min(100.0, max(0.0, linear_factor * 100.0 * self.multipath_factor))

    @property
    def is_reliable(self) -> bool:
        """Check if path provides reliable communication.

        Returns:
            True if quality is GOOD or better
        """
        return self.quality in (PropagationQuality.EXCELLENT, PropagationQuality.GOOD)


class TerrainProvider(Protocol):
    """Protocol for terrain elevation data providers."""

    def get_elevation(self, lat: float, lon: float) -> float:
        """Get terrain elevation at position.

        Args:
            lat: Latitude in degrees
            lon: Longitude in degrees

        Returns:
            Elevation in feet MSL
        """
        ...

    def get_elevation_profile(
        self,
        lat1: float,
        lon1: float,
        lat2: float,
        lon2: float,
        num_points: int = 100,
    ) -> list[tuple[float, float, float]]:
        """Get terrain elevation profile along path.

        Args:
            lat1: Start latitude
            lon1: Start longitude
            lat2: End latitude
            lon2: End longitude
            num_points: Number of sample points

        Returns:
            List of (lat, lon, elevation_ft) tuples
        """
        ...


class SimpleTerrain:
    """Simple terrain model using major elevation zones.

    Provides approximate terrain elevations for basic propagation
    analysis when detailed terrain data is not available.

    Major elevation zones (US-centric for now):
    - Coastal/Plains: 0-1000 ft
    - Appalachians: 1000-6000 ft
    - Rockies: 5000-14000 ft
    - Sierra Nevada: 4000-14000 ft
    """

    # Major mountain ranges (simplified bounding boxes)
    # Format: (lat_min, lat_max, lon_min, lon_max, base_ft, peak_ft)
    ELEVATION_ZONES = [
        # Rocky Mountains
        (35.0, 49.0, -115.0, -105.0, 5000.0, 14000.0),
        # Sierra Nevada
        (35.0, 42.0, -122.0, -118.0, 4000.0, 14000.0),
        # Cascade Range
        (42.0, 49.0, -123.0, -120.0, 3000.0, 14000.0),
        # Appalachians
        (35.0, 45.0, -85.0, -75.0, 1000.0, 6000.0),
        # Alps (European)
        (45.0, 48.0, 5.0, 17.0, 3000.0, 15000.0),
        # Himalayas (simplified)
        (27.0, 35.0, 75.0, 95.0, 10000.0, 29000.0),
    ]

    # Default coastal/plains elevation
    DEFAULT_ELEVATION_FT = 500.0

    def get_elevation(self, lat: float, lon: float) -> float:
        """Get approximate terrain elevation at position.

        Args:
            lat: Latitude in degrees
            lon: Longitude in degrees

        Returns:
            Approximate elevation in feet MSL
        """
        for lat_min, lat_max, lon_min, lon_max, base, peak in self.ELEVATION_ZONES:
            if lat_min <= lat <= lat_max and lon_min <= lon <= lon_max:
                # Simple interpolation within zone
                # Higher in center of zone
                lat_factor = 1.0 - 2.0 * abs((lat - (lat_min + lat_max) / 2) / (lat_max - lat_min))
                lon_factor = 1.0 - 2.0 * abs((lon - (lon_min + lon_max) / 2) / (lon_max - lon_min))
                factor = max(0.0, min(1.0, lat_factor * lon_factor))
                return base + factor * (peak - base)

        return self.DEFAULT_ELEVATION_FT

    def get_elevation_profile(
        self,
        lat1: float,
        lon1: float,
        lat2: float,
        lon2: float,
        num_points: int = 100,
    ) -> list[tuple[float, float, float]]:
        """Get terrain elevation profile along path.

        Args:
            lat1: Start latitude
            lon1: Start longitude
            lat2: End latitude
            lon2: End longitude
            num_points: Number of sample points

        Returns:
            List of (lat, lon, elevation_ft) tuples
        """
        profile = []
        for i in range(num_points):
            t = i / (num_points - 1) if num_points > 1 else 0.0
            lat = lat1 + t * (lat2 - lat1)
            lon = lon1 + t * (lon2 - lon1)
            elev = self.get_elevation(lat, lon)
            profile.append((lat, lon, elev))
        return profile


class PropagationCalculator:
    """Core propagation calculations for VHF radio.

    Implements ITU-R and ICAO propagation models for aviation
    VHF frequencies (118-137 MHz).
    """

    # Physical constants
    EARTH_RADIUS_NM = 3440.065  # Nautical miles
    EARTH_RADIUS_FT = 20_925_524.9  # Feet
    K_FACTOR = 4.0 / 3.0  # Effective Earth radius factor for refraction

    # VHF frequency (center of aviation band)
    VHF_FREQUENCY_MHZ = 127.5

    # Speed of light
    C_METERS_SEC = 299792458.0

    @classmethod
    def calculate_radio_horizon(cls, alt_ft: float) -> float:
        """Calculate radio horizon distance.

        The radio horizon is the maximum distance at which a radio
        signal can propagate via line-of-sight, accounting for
        atmospheric refraction (k-factor).

        Formula: d (nm) = 1.23 * sqrt(h (ft))

        Args:
            alt_ft: Altitude in feet MSL

        Returns:
            Radio horizon distance in nautical miles
        """
        if alt_ft <= 0:
            return 0.0
        return 1.23 * math.sqrt(alt_ft)

    @classmethod
    def calculate_combined_horizon(
        cls,
        alt1_ft: float,
        alt2_ft: float,
    ) -> float:
        """Calculate combined radio horizon for two stations.

        The maximum LOS distance between two stations is the sum
        of their individual radio horizons.

        Args:
            alt1_ft: First station altitude in feet
            alt2_ft: Second station altitude in feet

        Returns:
            Combined horizon distance in nautical miles
        """
        return cls.calculate_radio_horizon(alt1_ft) + cls.calculate_radio_horizon(alt2_ft)

    @classmethod
    def calculate_distance_nm(
        cls,
        lat1: float,
        lon1: float,
        lat2: float,
        lon2: float,
    ) -> float:
        """Calculate great circle distance between points.

        Uses haversine formula for accuracy.

        Args:
            lat1: First point latitude
            lon1: First point longitude
            lat2: Second point latitude
            lon2: Second point longitude

        Returns:
            Distance in nautical miles
        """
        lat1_rad = math.radians(lat1)
        lat2_rad = math.radians(lat2)
        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)

        a = (math.sin(dlat / 2) ** 2 +
             math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon / 2) ** 2)
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

        return cls.EARTH_RADIUS_NM * c

    @classmethod
    def calculate_slant_range_nm(
        cls,
        horizontal_nm: float,
        alt1_ft: float,
        alt2_ft: float,
    ) -> float:
        """Calculate slant range (3D distance) between two points.

        Args:
            horizontal_nm: Horizontal distance in nm
            alt1_ft: First point altitude in feet
            alt2_ft: Second point altitude in feet

        Returns:
            Slant range in nautical miles
        """
        # Convert altitude difference to nm
        alt_diff_nm = abs(alt2_ft - alt1_ft) / 6076.12  # feet per nm
        return math.sqrt(horizontal_nm ** 2 + alt_diff_nm ** 2)

    @classmethod
    def calculate_free_space_loss(
        cls,
        distance_nm: float,
        frequency_mhz: float = VHF_FREQUENCY_MHZ,
    ) -> float:
        """Calculate free space path loss.

        ITU-R P.525 formula:
        L_fs = 32.44 + 20*log10(f_MHz) + 20*log10(d_km)

        Args:
            distance_nm: Distance in nautical miles
            frequency_mhz: Frequency in MHz

        Returns:
            Free space loss in dB
        """
        if distance_nm <= 0:
            return 0.0

        distance_km = distance_nm * 1.852
        loss = 32.44 + 20 * math.log10(frequency_mhz) + 20 * math.log10(distance_km)
        return max(0.0, loss)

    @classmethod
    def calculate_fresnel_radius(
        cls,
        distance_nm: float,
        distance_to_point_nm: float,
        frequency_mhz: float = VHF_FREQUENCY_MHZ,
    ) -> float:
        """Calculate first Fresnel zone radius at a point along path.

        The Fresnel zone is the ellipsoid around the direct ray path
        where reflections could constructively/destructively interfere.
        60% clearance of first Fresnel zone is typically required.

        Args:
            distance_nm: Total path distance
            distance_to_point_nm: Distance from transmitter to point
            frequency_mhz: Frequency in MHz

        Returns:
            First Fresnel zone radius in feet
        """
        if distance_nm <= 0 or distance_to_point_nm <= 0:
            return 0.0

        d1_m = distance_to_point_nm * 1852
        d2_m = (distance_nm - distance_to_point_nm) * 1852
        d_total_m = distance_nm * 1852

        if d2_m <= 0:
            return 0.0

        wavelength_m = cls.C_METERS_SEC / (frequency_mhz * 1e6)

        # First Fresnel zone radius
        radius_m = math.sqrt((wavelength_m * d1_m * d2_m) / d_total_m)
        return radius_m * 3.28084  # Convert to feet

    @classmethod
    def calculate_diffraction_loss(
        cls,
        clearance_ft: float,
        fresnel_radius_ft: float,
    ) -> float:
        """Calculate knife-edge diffraction loss.

        Uses simplified ITU-R P.526 knife-edge model.

        Args:
            clearance_ft: Clearance above obstacle (negative if blocked)
            fresnel_radius_ft: First Fresnel zone radius at obstacle

        Returns:
            Diffraction loss in dB
        """
        if fresnel_radius_ft <= 0:
            return 0.0

        # Normalized clearance (v parameter)
        v = -clearance_ft / fresnel_radius_ft * math.sqrt(2)

        if v <= -1.0:
            return 0.0  # Clear of Fresnel zone
        elif v >= 1.0:
            # Heavily blocked, use asymptotic formula
            return 13.0 + 20 * math.log10(v)
        else:
            # Transition region
            return 6.0 + 9.0 * v + 1.27 * v * v

    @classmethod
    def check_los_terrain(
        cls,
        aircraft_lat: float,
        aircraft_lon: float,
        aircraft_alt_ft: float,
        facility_lat: float,
        facility_lon: float,
        facility_alt_ft: float,
        terrain_profile: list[tuple[float, float, float]],
    ) -> tuple[bool, float, float, float]:
        """Check line-of-sight against terrain profile.

        Args:
            aircraft_lat: Aircraft latitude
            aircraft_lon: Aircraft longitude
            aircraft_alt_ft: Aircraft altitude MSL
            facility_lat: Facility latitude
            facility_lon: Facility longitude
            facility_alt_ft: Facility altitude MSL
            terrain_profile: List of (lat, lon, elevation_ft) along path

        Returns:
            Tuple of (los_clear, min_clearance_ft, peak_terrain_ft, peak_distance_nm)
        """
        if not terrain_profile:
            return True, 99999.0, 0.0, 0.0

        total_dist = cls.calculate_distance_nm(
            aircraft_lat, aircraft_lon,
            facility_lat, facility_lon
        )

        if total_dist <= 0:
            return True, 99999.0, 0.0, 0.0

        min_clearance = 99999.0
        peak_terrain = 0.0
        peak_distance = 0.0
        los_clear = True

        for i, (lat, lon, terrain_ft) in enumerate(terrain_profile):
            if terrain_ft > peak_terrain:
                peak_terrain = terrain_ft
                peak_distance = cls.calculate_distance_nm(
                    facility_lat, facility_lon, lat, lon
                )

            # Calculate expected altitude of LOS ray at this point
            dist_from_facility = cls.calculate_distance_nm(
                facility_lat, facility_lon, lat, lon
            )
            t = dist_from_facility / total_dist if total_dist > 0 else 0

            # Linear interpolation of altitude along ray
            # (simplified - doesn't account for Earth curvature)
            los_alt = facility_alt_ft + t * (aircraft_alt_ft - facility_alt_ft)

            # Account for Earth curvature (simplified)
            # Curvature drop: h = d^2 / (2 * R_eff)
            effective_radius = cls.EARTH_RADIUS_FT * cls.K_FACTOR
            curvature_drop = (dist_from_facility * 6076.12) ** 2 / (2 * effective_radius)

            effective_los_alt = los_alt - curvature_drop
            clearance = effective_los_alt - terrain_ft

            if clearance < min_clearance:
                min_clearance = clearance

            if clearance <= 0:
                los_clear = False

        return los_clear, min_clearance, peak_terrain, peak_distance


class TerrainPropagationAnalyzer:
    """Terrain-aware VHF propagation analyzer.

    Combines terrain data with propagation calculations to assess
    radio path quality between aircraft and ground facilities.
    """

    # Quality thresholds
    EXCELLENT_FRESNEL_PCT = 100.0  # Full first Fresnel zone clearance
    GOOD_FRESNEL_PCT = 60.0  # Standard minimum clearance
    MARGINAL_FRESNEL_PCT = 30.0  # Partial clearance

    MARGINAL_SIGNAL_LOSS_DB = 6.0
    POOR_SIGNAL_LOSS_DB = 12.0

    def __init__(
        self,
        terrain_provider: Optional[TerrainProvider] = None,
    ):
        """Initialize propagation analyzer.

        Args:
            terrain_provider: Source of terrain elevation data.
                              If None, uses SimpleTerrain.
        """
        self._terrain = terrain_provider or SimpleTerrain()
        self._cache: dict[tuple, PropagationPath] = {}
        self._cache_timeout_sec = 30.0
        self._analysis_callbacks: list[Callable[[PropagationPath], None]] = []

    def analyze_path(
        self,
        aircraft_lat: float,
        aircraft_lon: float,
        aircraft_alt_ft: float,
        facility_lat: float,
        facility_lon: float,
        facility_alt_ft: float = 100.0,
        frequency_mhz: float = PropagationCalculator.VHF_FREQUENCY_MHZ,
    ) -> PropagationPath:
        """Analyze propagation path between aircraft and facility.

        Args:
            aircraft_lat: Aircraft latitude
            aircraft_lon: Aircraft longitude
            aircraft_alt_ft: Aircraft altitude MSL in feet
            facility_lat: Ground facility latitude
            facility_lon: Ground facility longitude
            facility_alt_ft: Facility antenna altitude MSL in feet
            frequency_mhz: Operating frequency in MHz

        Returns:
            PropagationPath with complete analysis
        """
        # Create path object
        path = PropagationPath(
            aircraft_lat=aircraft_lat,
            aircraft_lon=aircraft_lon,
            aircraft_alt_ft=aircraft_alt_ft,
            facility_lat=facility_lat,
            facility_lon=facility_lon,
            facility_alt_ft=facility_alt_ft,
        )

        # Calculate horizontal distance
        horiz_dist = PropagationCalculator.calculate_distance_nm(
            aircraft_lat, aircraft_lon, facility_lat, facility_lon
        )

        # Calculate slant range
        path.distance_nm = PropagationCalculator.calculate_slant_range_nm(
            horiz_dist, aircraft_alt_ft, facility_alt_ft
        )

        # Check radio horizon
        combined_horizon = PropagationCalculator.calculate_combined_horizon(
            aircraft_alt_ft, facility_alt_ft
        )

        if horiz_dist > combined_horizon:
            path.los_available = False
            path.issues.append(PropagationIssue.BELOW_HORIZON)
            path.quality = PropagationQuality.BLOCKED
            path.signal_loss_db = 999.0  # Effectively blocked
            self._notify_analysis(path)
            return path

        # Get terrain profile
        terrain_profile = self._terrain.get_elevation_profile(
            facility_lat, facility_lon,
            aircraft_lat, aircraft_lon,
            num_points=max(10, int(horiz_dist * 5))  # More points for longer paths
        )

        # Check LOS against terrain
        los_clear, min_clearance, peak_terrain, peak_distance = \
            PropagationCalculator.check_los_terrain(
                aircraft_lat, aircraft_lon, aircraft_alt_ft,
                facility_lat, facility_lon, facility_alt_ft,
                terrain_profile
            )

        path.terrain_clearance_ft = min_clearance
        path.peak_terrain_ft = peak_terrain
        path.peak_terrain_distance_nm = peak_distance
        path.los_available = los_clear

        if not los_clear:
            path.issues.append(PropagationIssue.TERRAIN_BLOCK)

        # Calculate free space loss
        path.free_space_loss_db = PropagationCalculator.calculate_free_space_loss(
            path.distance_nm, frequency_mhz
        )

        # Calculate Fresnel clearance at peak terrain point
        if peak_distance > 0 and horiz_dist > 0:
            fresnel_radius = PropagationCalculator.calculate_fresnel_radius(
                horiz_dist, peak_distance, frequency_mhz
            )

            if fresnel_radius > 0 and path.terrain_clearance_ft < fresnel_radius:
                path.fresnel_clearance_pct = (path.terrain_clearance_ft / fresnel_radius) * 100.0
                path.fresnel_clearance_pct = max(0.0, min(100.0, path.fresnel_clearance_pct))

                if path.fresnel_clearance_pct < 60.0:
                    path.issues.append(PropagationIssue.FRESNEL_INTRUSION)

                # Calculate diffraction loss
                path.diffraction_loss_db = PropagationCalculator.calculate_diffraction_loss(
                    path.terrain_clearance_ft, fresnel_radius
                )
            else:
                path.fresnel_clearance_pct = 100.0
        else:
            path.fresnel_clearance_pct = 100.0

        # Calculate multipath factor (simplified model)
        # Lower altitudes and over water/flat terrain have more multipath
        if aircraft_alt_ft < 5000:
            path.multipath_factor = 0.85 + 0.15 * (aircraft_alt_ft / 5000.0)
        else:
            path.multipath_factor = 1.0

        if path.multipath_factor < 0.9:
            path.issues.append(PropagationIssue.MULTIPATH)

        # Total signal loss
        path.signal_loss_db = path.free_space_loss_db + path.diffraction_loss_db

        # Assess overall quality
        path.quality = self._assess_quality(path)

        # Clear issues list if no problems
        if PropagationIssue.NONE in path.issues:
            path.issues.remove(PropagationIssue.NONE)

        self._notify_analysis(path)
        return path

    def _assess_quality(self, path: PropagationPath) -> PropagationQuality:
        """Assess overall propagation quality.

        Args:
            path: Analyzed propagation path

        Returns:
            Quality assessment
        """
        if not path.los_available:
            return PropagationQuality.BLOCKED

        if PropagationIssue.TERRAIN_BLOCK in path.issues:
            # Terrain blockage but might have diffraction path
            if path.diffraction_loss_db > self.POOR_SIGNAL_LOSS_DB:
                return PropagationQuality.BLOCKED
            elif path.diffraction_loss_db > self.MARGINAL_SIGNAL_LOSS_DB:
                return PropagationQuality.POOR
            else:
                return PropagationQuality.MARGINAL

        if path.fresnel_clearance_pct >= self.EXCELLENT_FRESNEL_PCT:
            if path.signal_loss_db <= self.MARGINAL_SIGNAL_LOSS_DB:
                return PropagationQuality.EXCELLENT
            else:
                return PropagationQuality.GOOD

        if path.fresnel_clearance_pct >= self.GOOD_FRESNEL_PCT:
            return PropagationQuality.GOOD

        if path.fresnel_clearance_pct >= self.MARGINAL_FRESNEL_PCT:
            return PropagationQuality.MARGINAL

        return PropagationQuality.POOR

    def check_coverage(
        self,
        facility_lat: float,
        facility_lon: float,
        facility_alt_ft: float,
        coverage_radius_nm: float,
        altitude_ft: float,
        grid_points: int = 36,
    ) -> list[PropagationPath]:
        """Check coverage pattern around a facility.

        Analyzes propagation in multiple directions to map coverage.

        Args:
            facility_lat: Facility latitude
            facility_lon: Facility longitude
            facility_alt_ft: Facility altitude
            coverage_radius_nm: Radius to check
            altitude_ft: Aircraft altitude for analysis
            grid_points: Number of azimuth directions to check

        Returns:
            List of PropagationPath for each direction
        """
        paths = []

        for i in range(grid_points):
            bearing_rad = (2 * math.pi * i) / grid_points

            # Calculate point at coverage radius
            # Simple approximation (not accounting for great circle)
            nm_per_deg_lat = 60.0
            nm_per_deg_lon = 60.0 * math.cos(math.radians(facility_lat))

            dlat = (coverage_radius_nm * math.cos(bearing_rad)) / nm_per_deg_lat
            dlon = (coverage_radius_nm * math.sin(bearing_rad)) / nm_per_deg_lon

            aircraft_lat = facility_lat + dlat
            aircraft_lon = facility_lon + dlon

            path = self.analyze_path(
                aircraft_lat, aircraft_lon, altitude_ft,
                facility_lat, facility_lon, facility_alt_ft
            )
            paths.append(path)

        return paths

    def find_minimum_altitude(
        self,
        aircraft_lat: float,
        aircraft_lon: float,
        facility_lat: float,
        facility_lon: float,
        facility_alt_ft: float = 100.0,
        target_quality: PropagationQuality = PropagationQuality.GOOD,
    ) -> float:
        """Find minimum altitude for acceptable communication.

        Binary search for minimum altitude that achieves target quality.

        Args:
            aircraft_lat: Aircraft latitude
            aircraft_lon: Aircraft longitude
            facility_lat: Facility latitude
            facility_lon: Facility longitude
            facility_alt_ft: Facility altitude
            target_quality: Required quality level

        Returns:
            Minimum altitude in feet for target quality
        """
        # Quality levels ordered from best to worst
        quality_order = [
            PropagationQuality.EXCELLENT,
            PropagationQuality.GOOD,
            PropagationQuality.MARGINAL,
            PropagationQuality.POOR,
            PropagationQuality.BLOCKED,
        ]

        target_index = quality_order.index(target_quality)

        # Binary search between 0 and 50000 ft
        low, high = 0.0, 50000.0

        while high - low > 100.0:  # 100 ft precision
            mid = (low + high) / 2.0
            path = self.analyze_path(
                aircraft_lat, aircraft_lon, mid,
                facility_lat, facility_lon, facility_alt_ft
            )

            current_index = quality_order.index(path.quality)
            if current_index <= target_index:
                high = mid
            else:
                low = mid

        return high

    def register_callback(
        self,
        callback: Callable[[PropagationPath], None],
    ) -> None:
        """Register callback for propagation analysis results.

        Args:
            callback: Function to call with analysis results
        """
        self._analysis_callbacks.append(callback)

    def _notify_analysis(self, path: PropagationPath) -> None:
        """Notify callbacks of analysis result.

        Args:
            path: Completed analysis
        """
        for callback in self._analysis_callbacks:
            callback(path)

    def get_statistics(self) -> dict:
        """Get analyzer statistics.

        Returns:
            Dictionary with statistics
        """
        return {
            "terrain_provider": type(self._terrain).__name__,
            "cache_size": len(self._cache),
            "callbacks_registered": len(self._analysis_callbacks),
        }


@dataclass
class PropagationEvent:
    """Propagation issue event for tracking.

    Attributes:
        callsign: Aircraft callsign
        issue_type: Type of propagation issue
        facility_id: Affected facility
        frequency_mhz: Affected frequency
        signal_loss_db: Signal attenuation
        start_time: When issue started
        resolved_time: When issue resolved
        path: Full propagation path analysis
    """

    callsign: str
    issue_type: PropagationIssue
    facility_id: str
    frequency_mhz: float
    signal_loss_db: float
    start_time: datetime = field(default_factory=datetime.now)
    resolved_time: Optional[datetime] = None
    path: Optional[PropagationPath] = None

    @property
    def is_active(self) -> bool:
        """Check if issue is still active."""
        return self.resolved_time is None

    @property
    def duration_sec(self) -> float:
        """Get issue duration in seconds."""
        end = self.resolved_time or datetime.now()
        return (end - self.start_time).total_seconds()

    def resolve(self) -> None:
        """Mark issue as resolved."""
        self.resolved_time = datetime.now()


class PropagationTracker:
    """Tracks propagation issues for multiple aircraft.

    Monitors aircraft positions and analyzes propagation to
    ATC facilities, detecting and tracking propagation problems.
    """

    def __init__(
        self,
        analyzer: Optional[TerrainPropagationAnalyzer] = None,
    ):
        """Initialize propagation tracker.

        Args:
            analyzer: Propagation analyzer to use
        """
        self._analyzer = analyzer or TerrainPropagationAnalyzer()
        self._events: list[PropagationEvent] = []
        self._last_analysis: dict[str, PropagationPath] = {}
        self._event_callbacks: list[Callable[[PropagationEvent], None]] = []

    def analyze_aircraft(
        self,
        callsign: str,
        aircraft_lat: float,
        aircraft_lon: float,
        aircraft_alt_ft: float,
        facility_id: str,
        facility_lat: float,
        facility_lon: float,
        facility_alt_ft: float = 100.0,
        frequency_mhz: float = PropagationCalculator.VHF_FREQUENCY_MHZ,
    ) -> PropagationPath:
        """Analyze propagation for an aircraft.

        Args:
            callsign: Aircraft callsign
            aircraft_lat: Aircraft latitude
            aircraft_lon: Aircraft longitude
            aircraft_alt_ft: Aircraft altitude
            facility_id: Facility identifier
            facility_lat: Facility latitude
            facility_lon: Facility longitude
            facility_alt_ft: Facility altitude
            frequency_mhz: Operating frequency

        Returns:
            Propagation path analysis
        """
        path = self._analyzer.analyze_path(
            aircraft_lat, aircraft_lon, aircraft_alt_ft,
            facility_lat, facility_lon, facility_alt_ft,
            frequency_mhz
        )

        # Track issues
        previous = self._last_analysis.get(callsign)
        self._last_analysis[callsign] = path

        # Check for new issues
        for issue in path.issues:
            if issue == PropagationIssue.NONE:
                continue

            # Check if this is a new issue
            previous_issues = previous.issues if previous else []
            if issue not in previous_issues:
                event = PropagationEvent(
                    callsign=callsign,
                    issue_type=issue,
                    facility_id=facility_id,
                    frequency_mhz=frequency_mhz,
                    signal_loss_db=path.signal_loss_db,
                    path=path,
                )
                self._events.append(event)
                self._notify_event(event)

        # Check for resolved issues
        if previous:
            for prev_issue in previous.issues:
                if prev_issue not in path.issues:
                    # Issue resolved
                    for event in self._events:
                        if (event.callsign == callsign and
                            event.issue_type == prev_issue and
                            event.is_active):
                            event.resolve()

        return path

    def get_active_issues(
        self,
        callsign: Optional[str] = None,
    ) -> list[PropagationEvent]:
        """Get active propagation issues.

        Args:
            callsign: Filter by callsign (None for all)

        Returns:
            List of active issues
        """
        events = [e for e in self._events if e.is_active]
        if callsign:
            events = [e for e in events if e.callsign == callsign]
        return events

    def get_path(self, callsign: str) -> Optional[PropagationPath]:
        """Get last analyzed path for aircraft.

        Args:
            callsign: Aircraft callsign

        Returns:
            Last PropagationPath if analyzed
        """
        return self._last_analysis.get(callsign)

    def remove_aircraft(self, callsign: str) -> None:
        """Stop tracking an aircraft.

        Args:
            callsign: Aircraft callsign to remove
        """
        self._last_analysis.pop(callsign, None)
        # Resolve any active events for this aircraft
        for event in self._events:
            if event.callsign == callsign and event.is_active:
                event.resolve()

    def register_callback(
        self,
        callback: Callable[[PropagationEvent], None],
    ) -> None:
        """Register callback for propagation events.

        Args:
            callback: Function to call on new events
        """
        self._event_callbacks.append(callback)

    def _notify_event(self, event: PropagationEvent) -> None:
        """Notify callbacks of event.

        Args:
            event: New propagation event
        """
        for callback in self._event_callbacks:
            callback(event)

    def get_all_tracked(self) -> list[str]:
        """Get all tracked aircraft callsigns.

        Returns:
            List of callsigns being tracked
        """
        return list(self._last_analysis.keys())

    def get_statistics(self) -> dict:
        """Get tracker statistics.

        Returns:
            Dictionary with statistics
        """
        active = [e for e in self._events if e.is_active]
        by_type = {}
        for event in active:
            type_name = event.issue_type.value
            by_type[type_name] = by_type.get(type_name, 0) + 1

        return {
            "tracked_aircraft": len(self._last_analysis),
            "total_events": len(self._events),
            "active_issues": len(active),
            "issues_by_type": by_type,
        }


# Factory functions

def create_propagation_analyzer(
    terrain_provider: Optional[TerrainProvider] = None,
) -> TerrainPropagationAnalyzer:
    """Create a terrain propagation analyzer.

    Args:
        terrain_provider: Optional terrain data source

    Returns:
        Configured TerrainPropagationAnalyzer
    """
    return TerrainPropagationAnalyzer(terrain_provider)


def create_propagation_tracker(
    analyzer: Optional[TerrainPropagationAnalyzer] = None,
) -> PropagationTracker:
    """Create a propagation tracker.

    Args:
        analyzer: Optional propagation analyzer

    Returns:
        Configured PropagationTracker
    """
    return PropagationTracker(analyzer)
