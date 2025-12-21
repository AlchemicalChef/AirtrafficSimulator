"""Primary and Secondary Surveillance Radar simulation.

Provides realistic simulation of:
- Primary Surveillance Radar (PSR): Skin-echo radar detection
- Secondary Surveillance Radar (SSR): Transponder-based surveillance
- Airport Surveillance Radar (ASR-9, ASR-11)
- Air Route Surveillance Radar (ARSR-4)
- Precision Approach Radar (PAR)

Radar Characteristics:
- Range: 60 nm (terminal) to 250 nm (en-route)
- Update rate: 4-12 seconds depending on rotation rate
- Azimuth accuracy: 0.1° (Mode S) to 0.5° (conventional)
- Range accuracy: 30m (Mode S) to 200m (PSR)

References:
    - ICAO Annex 10 Vol IV - Surveillance Radar
    - FAA Order 6310.20 - Radar Maintenance
    - EUROCONTROL Radar Sensor Performance Analysis
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional
import math
import random


class RadarType(Enum):
    """Types of surveillance radar."""

    ASR_9 = "asr_9"  # Airport Surveillance Radar (terminal)
    ASR_11 = "asr_11"  # Digital ASR (terminal)
    ARSR_4 = "arsr_4"  # Air Route Surveillance Radar (en-route)
    PSR_ONLY = "psr_only"  # Primary only
    SSR_ONLY = "ssr_only"  # Mode A/C/S only
    PAR = "par"  # Precision Approach Radar


class SSRMode(Enum):
    """Secondary Surveillance Radar modes."""

    MODE_A = "mode_a"  # Identity only
    MODE_C = "mode_c"  # Identity + altitude
    MODE_S = "mode_s"  # Selective with data link


class TargetType(Enum):
    """Radar target classification."""

    UNKNOWN = "unknown"
    PRIMARY_ONLY = "primary_only"  # PSR only (no transponder)
    SECONDARY = "secondary"  # SSR only
    COMBINED = "combined"  # PSR + SSR correlated
    COASTED = "coasted"  # Previously tracked, now predicted


@dataclass
class RadarConfig:
    """Configuration for radar system."""

    # Basic parameters
    radar_type: RadarType = RadarType.ASR_11
    name: str = "RADAR"

    # Position
    latitude: float = 0.0
    longitude: float = 0.0
    elevation_ft: float = 0.0
    antenna_height_ft: float = 100.0

    # Coverage
    max_range_nm: float = 60.0  # Maximum detection range
    min_range_nm: float = 0.5  # Minimum range (ground clutter)
    max_altitude_ft: float = 60000.0  # Coverage ceiling
    min_altitude_ft: float = 0.0  # Coverage floor

    # PSR parameters
    psr_enabled: bool = True
    psr_range_nm: float = 60.0
    psr_sensitivity_dbm: float = -100.0  # Receiver sensitivity
    psr_min_rcs_m2: float = 1.0  # Minimum radar cross section

    # SSR parameters
    ssr_enabled: bool = True
    ssr_mode: SSRMode = SSRMode.MODE_S
    ssr_range_nm: float = 120.0  # SSR typically longer range

    # Timing
    rotation_rate_rpm: float = 12.0  # Antenna rotation rate
    update_interval_sec: float = 5.0  # Time between updates

    # Accuracy
    azimuth_accuracy_deg: float = 0.15  # Mode S accuracy
    range_accuracy_nm: float = 0.02  # ~120 feet
    altitude_accuracy_ft: float = 75.0  # Altitude quantization

    # Detection probability
    psr_pd: float = 0.90  # PSR detection probability
    ssr_pd: float = 0.99  # SSR detection probability

    # False alarm
    psr_pfa: float = 1e-6  # PSR false alarm rate

    # Clutter
    ground_clutter_range_nm: float = 10.0
    weather_clutter_enabled: bool = True


@dataclass
class RadarReturn:
    """Single radar return (blip)."""

    timestamp: datetime
    radar_id: str

    # Position
    range_nm: float
    azimuth_deg: float  # True bearing from radar
    altitude_ft: Optional[float] = None  # From SSR

    # Target info
    target_type: TargetType = TargetType.UNKNOWN
    squawk: Optional[str] = None  # Mode A code
    icao_address: Optional[str] = None  # Mode S address

    # Quality
    signal_strength_db: float = 0.0
    psr_hit: bool = False
    ssr_hit: bool = False

    # Calculated position (lat/lon from radar)
    latitude: float = 0.0
    longitude: float = 0.0

    # Errors (for simulation)
    range_error_nm: float = 0.0
    azimuth_error_deg: float = 0.0
    altitude_error_ft: float = 0.0


@dataclass
class RadarTrack:
    """Radar track (correlated returns over time)."""

    track_id: str
    icao_address: Optional[str] = None
    callsign: Optional[str] = None

    # Current state
    latitude: float = 0.0
    longitude: float = 0.0
    altitude_ft: float = 0.0
    ground_speed_kts: float = 0.0
    heading_deg: float = 0.0
    vertical_rate_fpm: float = 0.0

    # Track info
    squawk: Optional[str] = None
    target_type: TargetType = TargetType.COMBINED
    track_quality: int = 0  # 0-15

    # Timing
    first_seen: Optional[datetime] = None
    last_seen: Optional[datetime] = None
    update_count: int = 0
    coasted_count: int = 0  # Number of missed updates

    # History for velocity calculation
    _position_history: list[tuple[datetime, float, float, float]] = field(
        default_factory=list
    )

    def update_from_return(self, ret: RadarReturn) -> None:
        """Update track from radar return.

        Args:
            ret: New radar return
        """
        now = ret.timestamp

        if self.first_seen is None:
            self.first_seen = now

        self.last_seen = now
        self.update_count += 1
        self.coasted_count = 0

        # Store position history
        self._position_history.append(
            (now, ret.latitude, ret.longitude, ret.altitude_ft or 0.0)
        )

        # Keep last 10 positions
        if len(self._position_history) > 10:
            self._position_history.pop(0)

        # Update position
        self.latitude = ret.latitude
        self.longitude = ret.longitude
        if ret.altitude_ft is not None:
            self.altitude_ft = ret.altitude_ft

        # Update from SSR
        if ret.squawk:
            self.squawk = ret.squawk
        if ret.icao_address:
            self.icao_address = ret.icao_address

        self.target_type = ret.target_type

        # Calculate velocity from history
        self._calculate_velocity()

    def _calculate_velocity(self) -> None:
        """Calculate velocity from position history."""
        if len(self._position_history) < 2:
            return

        # Use last two positions
        t1, lat1, lon1, alt1 = self._position_history[-2]
        t2, lat2, lon2, alt2 = self._position_history[-1]

        dt = (t2 - t1).total_seconds()
        if dt <= 0:
            return

        # Calculate distance (nm)
        dlat = lat2 - lat1
        dlon = lon2 - lon1

        # Approximate nm per degree at this latitude
        nm_per_deg_lat = 60.0
        nm_per_deg_lon = 60.0 * math.cos(math.radians(lat1))

        dx = dlon * nm_per_deg_lon
        dy = dlat * nm_per_deg_lat
        distance_nm = math.sqrt(dx**2 + dy**2)

        # Ground speed in knots
        self.ground_speed_kts = (distance_nm / dt) * 3600.0

        # Heading
        if distance_nm > 0.01:
            self.heading_deg = math.degrees(math.atan2(dx, dy)) % 360.0

        # Vertical rate
        dalt = alt2 - alt1
        self.vertical_rate_fpm = (dalt / dt) * 60.0

    def coast(self, now: datetime) -> None:
        """Coast track (predict position when no return).

        Args:
            now: Current time
        """
        if self.last_seen is None:
            return

        dt = (now - self.last_seen).total_seconds()
        self.coasted_count += 1

        # Simple linear extrapolation
        distance_nm = (self.ground_speed_kts / 3600.0) * dt

        # Move position
        heading_rad = math.radians(self.heading_deg)
        dlat = distance_nm * math.cos(heading_rad) / 60.0
        dlon = distance_nm * math.sin(heading_rad) / (60.0 * math.cos(math.radians(self.latitude)))

        self.latitude += dlat
        self.longitude += dlon

        # Altitude extrapolation
        self.altitude_ft += (self.vertical_rate_fpm / 60.0) * dt

        self.target_type = TargetType.COASTED

    @property
    def age_seconds(self) -> float:
        """Time since last update."""
        if self.last_seen is None:
            return float('inf')
        return (datetime.now() - self.last_seen).total_seconds()

    @property
    def is_stale(self) -> bool:
        """Check if track is stale (no updates for extended period)."""
        return self.coasted_count > 5


class SurveillanceRadar:
    """Primary and Secondary Surveillance Radar simulation.

    Simulates radar detection with realistic:
    - Coverage limitations (range, altitude, terrain)
    - Detection probability
    - Measurement errors
    - Target tracking and correlation
    """

    def __init__(self, config: RadarConfig):
        """Initialize radar.

        Args:
            config: Radar configuration
        """
        self.config = config
        self._tracks: dict[str, RadarTrack] = {}
        self._track_counter = 0
        self._last_update: Optional[datetime] = None
        self._current_azimuth = 0.0

    @property
    def radar_id(self) -> str:
        """Get radar identifier."""
        return self.config.name

    def process_targets(
        self,
        targets: list[dict],
        now: Optional[datetime] = None
    ) -> list[RadarReturn]:
        """Process all targets and generate returns.

        Args:
            targets: List of target dictionaries with position data
            now: Current time

        Returns:
            List of radar returns
        """
        if now is None:
            now = datetime.now()

        returns: list[RadarReturn] = []

        for target in targets:
            ret = self._detect_target(target, now)
            if ret is not None:
                returns.append(ret)

        # Update tracks
        self._update_tracks(returns, now)

        self._last_update = now
        return returns

    def _detect_target(
        self,
        target: dict,
        now: datetime
    ) -> Optional[RadarReturn]:
        """Attempt to detect a single target.

        Args:
            target: Target data dictionary
            now: Current time

        Returns:
            RadarReturn if detected, None otherwise
        """
        lat = target.get('latitude', 0.0)
        lon = target.get('longitude', 0.0)
        alt = target.get('altitude_ft', 0.0)

        # Calculate range and azimuth
        range_nm = self._calculate_range(lat, lon)
        azimuth_deg = self._calculate_azimuth(lat, lon)

        # Check range limits
        if range_nm < self.config.min_range_nm:
            return None
        if range_nm > self.config.max_range_nm:
            return None

        # Check altitude limits
        if alt < self.config.min_altitude_ft:
            return None
        if alt > self.config.max_altitude_ft:
            return None

        # Check line of sight (simplified - assume earth curvature)
        if not self._line_of_sight(range_nm, alt):
            return None

        # PSR detection
        psr_hit = False
        if self.config.psr_enabled and range_nm <= self.config.psr_range_nm:
            rcs = target.get('rcs_m2', 10.0)
            if rcs >= self.config.psr_min_rcs_m2:
                psr_hit = random.random() < self.config.psr_pd

        # SSR detection
        ssr_hit = False
        squawk = None
        icao_address = None
        if self.config.ssr_enabled and range_nm <= self.config.ssr_range_nm:
            if target.get('transponder_on', True):
                ssr_hit = random.random() < self.config.ssr_pd
                if ssr_hit:
                    squawk = target.get('squawk', '1200')
                    icao_address = target.get('icao_address')

        # Need at least one detection
        if not psr_hit and not ssr_hit:
            return None

        # Determine target type
        if psr_hit and ssr_hit:
            target_type = TargetType.COMBINED
        elif ssr_hit:
            target_type = TargetType.SECONDARY
        else:
            target_type = TargetType.PRIMARY_ONLY

        # Add measurement errors
        range_error = random.gauss(0, self.config.range_accuracy_nm)
        azimuth_error = random.gauss(0, self.config.azimuth_accuracy_deg)
        altitude_error = random.gauss(0, self.config.altitude_accuracy_ft) if ssr_hit else 0

        # Measured values
        meas_range = range_nm + range_error
        meas_azimuth = (azimuth_deg + azimuth_error) % 360.0
        meas_altitude = alt + altitude_error if ssr_hit else None

        # Calculate lat/lon from measured range/azimuth
        meas_lat, meas_lon = self._range_azimuth_to_latlon(meas_range, meas_azimuth)

        return RadarReturn(
            timestamp=now,
            radar_id=self.config.name,
            range_nm=meas_range,
            azimuth_deg=meas_azimuth,
            altitude_ft=meas_altitude,
            target_type=target_type,
            squawk=squawk,
            icao_address=icao_address,
            psr_hit=psr_hit,
            ssr_hit=ssr_hit,
            latitude=meas_lat,
            longitude=meas_lon,
            range_error_nm=range_error,
            azimuth_error_deg=azimuth_error,
            altitude_error_ft=altitude_error if ssr_hit else 0,
        )

    def _calculate_range(self, lat: float, lon: float) -> float:
        """Calculate range to target in nautical miles."""
        dlat = lat - self.config.latitude
        dlon = lon - self.config.longitude

        nm_per_deg_lat = 60.0
        nm_per_deg_lon = 60.0 * math.cos(math.radians(self.config.latitude))

        dx = dlon * nm_per_deg_lon
        dy = dlat * nm_per_deg_lat

        return math.sqrt(dx**2 + dy**2)

    def _calculate_azimuth(self, lat: float, lon: float) -> float:
        """Calculate azimuth to target in degrees true."""
        dlat = lat - self.config.latitude
        dlon = lon - self.config.longitude

        nm_per_deg_lat = 60.0
        nm_per_deg_lon = 60.0 * math.cos(math.radians(self.config.latitude))

        dx = dlon * nm_per_deg_lon
        dy = dlat * nm_per_deg_lat

        azimuth = math.degrees(math.atan2(dx, dy))
        return (azimuth + 360) % 360.0

    def _range_azimuth_to_latlon(
        self,
        range_nm: float,
        azimuth_deg: float
    ) -> tuple[float, float]:
        """Convert range/azimuth to lat/lon.

        Args:
            range_nm: Range in nautical miles
            azimuth_deg: Azimuth in degrees true

        Returns:
            Tuple of (latitude, longitude)
        """
        azimuth_rad = math.radians(azimuth_deg)

        dx = range_nm * math.sin(azimuth_rad)
        dy = range_nm * math.cos(azimuth_rad)

        nm_per_deg_lat = 60.0
        nm_per_deg_lon = 60.0 * math.cos(math.radians(self.config.latitude))

        lat = self.config.latitude + dy / nm_per_deg_lat
        lon = self.config.longitude + dx / nm_per_deg_lon

        return lat, lon

    def _line_of_sight(self, range_nm: float, altitude_ft: float) -> bool:
        """Check if target is above radar horizon.

        Uses 4/3 earth radius model for atmospheric refraction.

        Args:
            range_nm: Slant range in nm
            altitude_ft: Target altitude in feet

        Returns:
            True if target is visible
        """
        # Radar antenna altitude in feet
        radar_alt = self.config.elevation_ft + self.config.antenna_height_ft

        # 4/3 earth radius model
        # Horizon distance (nm) = 1.23 * sqrt(height in feet)
        radar_horizon = 1.23 * math.sqrt(radar_alt)
        target_horizon = 1.23 * math.sqrt(altitude_ft)

        max_range = radar_horizon + target_horizon
        return range_nm <= max_range

    def _update_tracks(
        self,
        returns: list[RadarReturn],
        now: datetime
    ) -> None:
        """Update track database from returns.

        Args:
            returns: List of radar returns
            now: Current time
        """
        used_returns: set[int] = set()

        # First, try to correlate with existing tracks
        for track_id, track in list(self._tracks.items()):
            best_return = None
            best_index = -1
            best_distance = float('inf')

            for i, ret in enumerate(returns):
                if i in used_returns:
                    continue

                # Calculate distance to track
                dlat = ret.latitude - track.latitude
                dlon = ret.longitude - track.longitude
                distance = math.sqrt(dlat**2 + dlon**2) * 60.0  # nm

                # Also check ICAO/squawk match
                icao_match = (
                    ret.icao_address and
                    track.icao_address and
                    ret.icao_address == track.icao_address
                )
                squawk_match = (
                    ret.squawk and
                    track.squawk and
                    ret.squawk == track.squawk
                )

                # Correlation gate (nm)
                max_gate = 2.0  # ~2 nm gate

                if icao_match or squawk_match:
                    max_gate = 5.0  # Larger gate for known targets

                if distance < max_gate and distance < best_distance:
                    best_return = ret
                    best_index = i
                    best_distance = distance

            if best_return is not None:
                track.update_from_return(best_return)
                used_returns.add(best_index)
            else:
                # Coast the track
                track.coast(now)

                # Drop stale tracks
                if track.is_stale:
                    del self._tracks[track_id]

        # Create new tracks for uncorrelated returns
        for i, ret in enumerate(returns):
            if i in used_returns:
                continue

            self._track_counter += 1
            track_id = f"T{self._track_counter:04d}"

            track = RadarTrack(
                track_id=track_id,
                icao_address=ret.icao_address,
                latitude=ret.latitude,
                longitude=ret.longitude,
                altitude_ft=ret.altitude_ft or 0.0,
                squawk=ret.squawk,
                target_type=ret.target_type,
                first_seen=now,
            )
            track.update_from_return(ret)
            self._tracks[track_id] = track

    def get_track(self, track_id: str) -> Optional[RadarTrack]:
        """Get track by ID.

        Args:
            track_id: Track identifier

        Returns:
            Track if found
        """
        return self._tracks.get(track_id)

    def get_track_by_icao(self, icao: str) -> Optional[RadarTrack]:
        """Get track by ICAO address.

        Args:
            icao: ICAO address

        Returns:
            Track if found
        """
        for track in self._tracks.values():
            if track.icao_address == icao:
                return track
        return None

    def get_all_tracks(self) -> list[RadarTrack]:
        """Get all active tracks.

        Returns:
            List of active tracks
        """
        return [t for t in self._tracks.values() if not t.is_stale]

    def get_tracks_in_range(
        self,
        center_lat: float,
        center_lon: float,
        range_nm: float
    ) -> list[RadarTrack]:
        """Get tracks within range of a point.

        Args:
            center_lat: Center latitude
            center_lon: Center longitude
            range_nm: Range in nautical miles

        Returns:
            List of tracks in range
        """
        result: list[RadarTrack] = []

        for track in self._tracks.values():
            if track.is_stale:
                continue

            dlat = track.latitude - center_lat
            dlon = track.longitude - center_lon

            nm_per_deg_lat = 60.0
            nm_per_deg_lon = 60.0 * math.cos(math.radians(center_lat))

            dx = dlon * nm_per_deg_lon
            dy = dlat * nm_per_deg_lat
            distance = math.sqrt(dx**2 + dy**2)

            if distance <= range_nm:
                result.append(track)

        return result

    def get_statistics(self) -> dict:
        """Get radar statistics.

        Returns:
            Dictionary with statistics
        """
        tracks = list(self._tracks.values())
        active = [t for t in tracks if not t.is_stale]
        coasted = [t for t in tracks if t.target_type == TargetType.COASTED]

        return {
            "radar_id": self.config.name,
            "radar_type": self.config.radar_type.value,
            "total_tracks": len(tracks),
            "active_tracks": len(active),
            "coasted_tracks": len(coasted),
            "psr_enabled": self.config.psr_enabled,
            "ssr_enabled": self.config.ssr_enabled,
            "ssr_mode": self.config.ssr_mode.value,
            "max_range_nm": self.config.max_range_nm,
        }


# Factory functions

def create_terminal_radar(
    name: str,
    latitude: float,
    longitude: float,
    elevation_ft: float = 0.0,
    range_nm: float = 60.0,
) -> SurveillanceRadar:
    """Create a terminal area radar (ASR-11 type).

    Args:
        name: Radar identifier
        latitude: Radar site latitude
        longitude: Radar site longitude
        elevation_ft: Site elevation
        range_nm: Maximum range

    Returns:
        Configured terminal radar
    """
    config = RadarConfig(
        radar_type=RadarType.ASR_11,
        name=name,
        latitude=latitude,
        longitude=longitude,
        elevation_ft=elevation_ft,
        max_range_nm=range_nm,
        psr_range_nm=range_nm,
        ssr_range_nm=range_nm * 2,
        rotation_rate_rpm=12.0,
        update_interval_sec=5.0,
    )
    return SurveillanceRadar(config)


def create_enroute_radar(
    name: str,
    latitude: float,
    longitude: float,
    elevation_ft: float = 0.0,
    range_nm: float = 250.0,
) -> SurveillanceRadar:
    """Create an en-route radar (ARSR-4 type).

    Args:
        name: Radar identifier
        latitude: Radar site latitude
        longitude: Radar site longitude
        elevation_ft: Site elevation
        range_nm: Maximum range

    Returns:
        Configured en-route radar
    """
    config = RadarConfig(
        radar_type=RadarType.ARSR_4,
        name=name,
        latitude=latitude,
        longitude=longitude,
        elevation_ft=elevation_ft,
        max_range_nm=range_nm,
        psr_range_nm=range_nm,
        ssr_range_nm=range_nm,
        rotation_rate_rpm=5.0,  # Slower for long range
        update_interval_sec=12.0,
        azimuth_accuracy_deg=0.2,
    )
    return SurveillanceRadar(config)


def create_par_radar(
    name: str,
    latitude: float,
    longitude: float,
    runway_heading: float,
    elevation_ft: float = 0.0,
) -> SurveillanceRadar:
    """Create a Precision Approach Radar.

    Args:
        name: Radar identifier
        latitude: Radar site latitude
        longitude: Radar site longitude
        runway_heading: Runway magnetic heading
        elevation_ft: Site elevation

    Returns:
        Configured PAR
    """
    config = RadarConfig(
        radar_type=RadarType.PAR,
        name=name,
        latitude=latitude,
        longitude=longitude,
        elevation_ft=elevation_ft,
        max_range_nm=20.0,
        psr_range_nm=20.0,
        ssr_enabled=False,  # PAR is typically PSR only
        rotation_rate_rpm=60.0,  # Fast scan
        update_interval_sec=1.0,
        azimuth_accuracy_deg=0.05,  # High precision
        range_accuracy_nm=0.01,
    )
    return SurveillanceRadar(config)


def create_ssr_only_radar(
    name: str,
    latitude: float,
    longitude: float,
    elevation_ft: float = 0.0,
    range_nm: float = 200.0,
) -> SurveillanceRadar:
    """Create a secondary-only radar.

    Args:
        name: Radar identifier
        latitude: Radar site latitude
        longitude: Radar site longitude
        elevation_ft: Site elevation
        range_nm: Maximum range

    Returns:
        Configured SSR-only radar
    """
    config = RadarConfig(
        radar_type=RadarType.SSR_ONLY,
        name=name,
        latitude=latitude,
        longitude=longitude,
        elevation_ft=elevation_ft,
        max_range_nm=range_nm,
        psr_enabled=False,
        ssr_range_nm=range_nm,
        rotation_rate_rpm=6.0,
        update_interval_sec=10.0,
    )
    return SurveillanceRadar(config)
