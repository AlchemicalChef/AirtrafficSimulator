"""Multi-sensor surveillance fusion.

Combines surveillance data from multiple sources into a unified
track picture with improved accuracy and reliability.

Fusion Hierarchy (by accuracy):
1. ADS-B (if available and verified)
2. MLAT (high accuracy in coverage area)
3. SSR/Mode S (good accuracy, wide coverage)
4. PSR only (position only, no altitude/ID)

Functions:
- Track correlation across sensors
- Position fusion (weighted by accuracy)
- Velocity estimation
- Track quality assessment
- Integrity monitoring

References:
    - EUROCAE ED-161 - SDPS Requirements
    - ICAO Doc 9924 - Aeronautical Surveillance Manual
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, IntEnum
from typing import Optional
import math


class SensorType(Enum):
    """Type of surveillance sensor."""

    ADSB = "adsb"
    RADAR_PSR = "radar_psr"
    RADAR_SSR = "radar_ssr"
    RADAR_COMBINED = "radar_combined"
    MLAT = "mlat"
    WAM = "wam"  # Wide Area Multilateration


class TrackSource(Enum):
    """Primary source of track data."""

    ADSB = "adsb"
    RADAR = "radar"
    MLAT = "mlat"
    FUSED = "fused"
    PREDICTED = "predicted"


class TrackQuality(IntEnum):
    """Track quality level."""

    INVALID = 0
    POOR = 1
    FAIR = 2
    GOOD = 3
    HIGH = 4
    EXCELLENT = 5


class IntegrityLevel(IntEnum):
    """Surveillance integrity level."""

    UNKNOWN = 0
    LOW = 1
    MEDIUM = 2
    HIGH = 3


@dataclass
class SensorReport:
    """Report from a single sensor."""

    sensor_id: str
    sensor_type: SensorType
    timestamp: datetime

    # Position
    latitude: float
    longitude: float
    altitude_ft: Optional[float] = None

    # Velocity
    ground_speed_kts: Optional[float] = None
    heading_deg: Optional[float] = None
    vertical_rate_fpm: Optional[float] = None

    # Identity
    icao_address: Optional[str] = None
    callsign: Optional[str] = None
    squawk: Optional[str] = None

    # Quality
    position_accuracy_m: float = 100.0  # Estimated position error
    velocity_accuracy_kts: float = 10.0  # Estimated velocity error
    integrity: IntegrityLevel = IntegrityLevel.MEDIUM

    # Status
    on_ground: bool = False
    emergency: bool = False


@dataclass
class FusedTrack:
    """Multi-sensor fused track."""

    track_id: str

    # Identity
    icao_address: Optional[str] = None
    callsign: Optional[str] = None
    squawk: Optional[str] = None

    # Position (fused)
    latitude: float = 0.0
    longitude: float = 0.0
    altitude_ft: float = 0.0

    # Velocity (fused)
    ground_speed_kts: float = 0.0
    heading_deg: float = 0.0
    vertical_rate_fpm: float = 0.0

    # Quality
    quality: TrackQuality = TrackQuality.INVALID
    position_accuracy_m: float = 0.0
    velocity_accuracy_kts: float = 0.0
    integrity: IntegrityLevel = IntegrityLevel.UNKNOWN

    # Source information
    primary_source: TrackSource = TrackSource.PREDICTED
    contributing_sensors: list[str] = field(default_factory=list)

    # Timing
    first_seen: Optional[datetime] = None
    last_update: Optional[datetime] = None
    update_count: int = 0
    coasted_count: int = 0

    # Status
    on_ground: bool = False
    emergency: bool = False

    # Sensor-specific data
    adsb_data: Optional[dict] = None
    mode_s_data: Optional[dict] = None
    radar_data: Optional[dict] = None

    @property
    def age_seconds(self) -> float:
        """Time since last update."""
        if self.last_update is None:
            return float('inf')
        return (datetime.now() - self.last_update).total_seconds()

    @property
    def is_coasting(self) -> bool:
        """Check if track is coasting."""
        return self.coasted_count > 0

    @property
    def is_stale(self) -> bool:
        """Check if track is stale."""
        return self.coasted_count > 5 or self.age_seconds > 30.0


@dataclass
class FusionConfig:
    """Configuration for sensor fusion."""

    # Correlation gates
    position_gate_nm: float = 3.0  # Max position difference for correlation
    altitude_gate_ft: float = 1000.0  # Max altitude difference
    velocity_gate_kts: float = 50.0  # Max velocity difference

    # Weighting
    adsb_weight: float = 1.0
    radar_weight: float = 0.8
    mlat_weight: float = 0.9

    # Track management
    track_initiation_count: int = 2
    coast_time_sec: float = 5.0
    drop_time_sec: float = 30.0

    # Quality thresholds
    min_quality_for_display: TrackQuality = TrackQuality.FAIR


class SensorFusion:
    """Multi-sensor surveillance fusion processor.

    Correlates and fuses data from multiple surveillance sources
    to produce a unified track picture.
    """

    def __init__(self, config: Optional[FusionConfig] = None):
        """Initialize sensor fusion.

        Args:
            config: Fusion configuration
        """
        self.config = config or FusionConfig()
        self._tracks: dict[str, FusedTrack] = {}
        self._track_counter = 0
        self._pending_reports: list[SensorReport] = []

    def process_report(self, report: SensorReport) -> Optional[FusedTrack]:
        """Process a single sensor report.

        Args:
            report: Sensor report

        Returns:
            Updated or new fused track
        """
        # Try to correlate with existing track
        correlated_track = self._correlate_report(report)

        if correlated_track is not None:
            self._fuse_into_track(correlated_track, report)
            return correlated_track

        # Check for track initiation
        if report.icao_address:
            # Create new track for identified target
            track = self._create_track(report)
            return track

        # Store for potential correlation
        self._pending_reports.append(report)
        self._cleanup_pending()

        return None

    def process_reports(self, reports: list[SensorReport]) -> list[FusedTrack]:
        """Process multiple sensor reports.

        Args:
            reports: List of sensor reports

        Returns:
            List of updated tracks
        """
        updated: list[FusedTrack] = []

        for report in reports:
            track = self.process_report(report)
            if track is not None and track not in updated:
                updated.append(track)

        return updated

    def _correlate_report(self, report: SensorReport) -> Optional[FusedTrack]:
        """Correlate report with existing tracks.

        Args:
            report: Sensor report

        Returns:
            Correlated track if found
        """
        # First, try ICAO address match
        if report.icao_address:
            for track in self._tracks.values():
                if track.icao_address == report.icao_address:
                    return track

        # Try squawk match with position gate
        if report.squawk:
            for track in self._tracks.values():
                if track.squawk == report.squawk:
                    if self._within_position_gate(track, report):
                        return track

        # Try position-based correlation
        best_track: Optional[FusedTrack] = None
        best_distance = float('inf')

        for track in self._tracks.values():
            if self._within_position_gate(track, report):
                distance = self._calculate_distance(track, report)
                if distance < best_distance:
                    best_distance = distance
                    best_track = track

        return best_track

    def _within_position_gate(
        self,
        track: FusedTrack,
        report: SensorReport
    ) -> bool:
        """Check if report is within correlation gate of track.

        Args:
            track: Existing track
            report: New report

        Returns:
            True if within gate
        """
        distance = self._calculate_distance(track, report)
        if distance > self.config.position_gate_nm:
            return False

        # Altitude gate (if both have altitude)
        if report.altitude_ft is not None and track.altitude_ft > 0:
            alt_diff = abs(report.altitude_ft - track.altitude_ft)
            if alt_diff > self.config.altitude_gate_ft:
                return False

        return True

    def _calculate_distance(
        self,
        track: FusedTrack,
        report: SensorReport
    ) -> float:
        """Calculate distance between track and report in nm.

        Args:
            track: Existing track
            report: New report

        Returns:
            Distance in nautical miles
        """
        dlat = report.latitude - track.latitude
        dlon = report.longitude - track.longitude

        nm_per_deg_lat = 60.0
        nm_per_deg_lon = 60.0 * math.cos(math.radians(track.latitude))

        dx = dlon * nm_per_deg_lon
        dy = dlat * nm_per_deg_lat

        return math.sqrt(dx**2 + dy**2)

    def _create_track(self, report: SensorReport) -> FusedTrack:
        """Create new track from report.

        Args:
            report: Sensor report

        Returns:
            New fused track
        """
        self._track_counter += 1
        track_id = f"F{self._track_counter:04d}"

        track = FusedTrack(
            track_id=track_id,
            icao_address=report.icao_address,
            callsign=report.callsign,
            squawk=report.squawk,
            latitude=report.latitude,
            longitude=report.longitude,
            altitude_ft=report.altitude_ft or 0.0,
            ground_speed_kts=report.ground_speed_kts or 0.0,
            heading_deg=report.heading_deg or 0.0,
            vertical_rate_fpm=report.vertical_rate_fpm or 0.0,
            position_accuracy_m=report.position_accuracy_m,
            velocity_accuracy_kts=report.velocity_accuracy_kts,
            integrity=report.integrity,
            primary_source=self._sensor_to_source(report.sensor_type),
            contributing_sensors=[report.sensor_id],
            first_seen=report.timestamp,
            last_update=report.timestamp,
            update_count=1,
            on_ground=report.on_ground,
            emergency=report.emergency,
        )

        self._update_track_quality(track)
        self._tracks[track_id] = track

        return track

    def _fuse_into_track(
        self,
        track: FusedTrack,
        report: SensorReport
    ) -> None:
        """Fuse report into existing track.

        Args:
            track: Target track
            report: New report
        """
        now = report.timestamp

        # Update identity if available
        if report.icao_address and not track.icao_address:
            track.icao_address = report.icao_address
        if report.callsign:
            track.callsign = report.callsign
        if report.squawk:
            track.squawk = report.squawk

        # Calculate weight for this sensor
        weight = self._get_sensor_weight(report)

        # Fuse position (weighted average)
        if track.update_count > 0:
            total_weight = 1.0 + weight  # Existing + new

            track.latitude = (
                track.latitude + weight * report.latitude
            ) / total_weight

            track.longitude = (
                track.longitude + weight * report.longitude
            ) / total_weight

            if report.altitude_ft is not None:
                track.altitude_ft = (
                    track.altitude_ft + weight * report.altitude_ft
                ) / total_weight
        else:
            track.latitude = report.latitude
            track.longitude = report.longitude
            if report.altitude_ft is not None:
                track.altitude_ft = report.altitude_ft

        # Fuse velocity
        if report.ground_speed_kts is not None:
            if track.ground_speed_kts > 0:
                track.ground_speed_kts = (
                    track.ground_speed_kts + weight * report.ground_speed_kts
                ) / (1.0 + weight)
            else:
                track.ground_speed_kts = report.ground_speed_kts

        if report.heading_deg is not None:
            track.heading_deg = report.heading_deg  # Use latest

        if report.vertical_rate_fpm is not None:
            track.vertical_rate_fpm = report.vertical_rate_fpm

        # Update accuracy (take best)
        if report.position_accuracy_m < track.position_accuracy_m:
            track.position_accuracy_m = report.position_accuracy_m

        if report.velocity_accuracy_kts < track.velocity_accuracy_kts:
            track.velocity_accuracy_kts = report.velocity_accuracy_kts

        # Update integrity (take highest)
        if report.integrity.value > track.integrity.value:
            track.integrity = report.integrity

        # Update source info
        if report.sensor_id not in track.contributing_sensors:
            track.contributing_sensors.append(report.sensor_id)

        source = self._sensor_to_source(report.sensor_type)
        if self._source_priority(source) > self._source_priority(track.primary_source):
            track.primary_source = source

        # Update status
        track.on_ground = report.on_ground
        track.emergency = report.emergency or track.emergency

        # Update timing
        track.last_update = now
        track.update_count += 1
        track.coasted_count = 0

        # Recalculate quality
        self._update_track_quality(track)

    def _get_sensor_weight(self, report: SensorReport) -> float:
        """Get fusion weight for sensor type.

        Args:
            report: Sensor report

        Returns:
            Weight factor (0-1)
        """
        base_weight = {
            SensorType.ADSB: self.config.adsb_weight,
            SensorType.RADAR_PSR: self.config.radar_weight * 0.5,
            SensorType.RADAR_SSR: self.config.radar_weight,
            SensorType.RADAR_COMBINED: self.config.radar_weight,
            SensorType.MLAT: self.config.mlat_weight,
            SensorType.WAM: self.config.mlat_weight * 0.9,
        }.get(report.sensor_type, 0.5)

        # Adjust by integrity
        integrity_factor = {
            IntegrityLevel.UNKNOWN: 0.5,
            IntegrityLevel.LOW: 0.7,
            IntegrityLevel.MEDIUM: 0.9,
            IntegrityLevel.HIGH: 1.0,
        }.get(report.integrity, 0.5)

        # Adjust by accuracy
        accuracy_factor = 1.0
        if report.position_accuracy_m > 100:
            accuracy_factor = 100 / report.position_accuracy_m

        return base_weight * integrity_factor * accuracy_factor

    def _sensor_to_source(self, sensor_type: SensorType) -> TrackSource:
        """Convert sensor type to track source.

        Args:
            sensor_type: Sensor type

        Returns:
            Track source
        """
        return {
            SensorType.ADSB: TrackSource.ADSB,
            SensorType.RADAR_PSR: TrackSource.RADAR,
            SensorType.RADAR_SSR: TrackSource.RADAR,
            SensorType.RADAR_COMBINED: TrackSource.RADAR,
            SensorType.MLAT: TrackSource.MLAT,
            SensorType.WAM: TrackSource.MLAT,
        }.get(sensor_type, TrackSource.RADAR)

    def _source_priority(self, source: TrackSource) -> int:
        """Get priority for track source.

        Args:
            source: Track source

        Returns:
            Priority (higher = better)
        """
        return {
            TrackSource.PREDICTED: 0,
            TrackSource.RADAR: 1,
            TrackSource.MLAT: 2,
            TrackSource.ADSB: 3,
            TrackSource.FUSED: 4,
        }.get(source, 0)

    def _update_track_quality(self, track: FusedTrack) -> None:
        """Update track quality assessment.

        Args:
            track: Track to assess
        """
        score = 0

        # Accuracy contribution
        if track.position_accuracy_m < 25:
            score += 2
        elif track.position_accuracy_m < 100:
            score += 1

        # Source contribution
        if track.primary_source == TrackSource.ADSB:
            score += 2
        elif track.primary_source == TrackSource.FUSED:
            score += 2
        elif track.primary_source == TrackSource.MLAT:
            score += 1

        # Multi-sensor contribution
        if len(track.contributing_sensors) >= 2:
            score += 1

        # Identity contribution
        if track.icao_address:
            score += 1

        # Integrity contribution
        if track.integrity == IntegrityLevel.HIGH:
            score += 1

        # Map to quality level
        if score >= 6:
            track.quality = TrackQuality.EXCELLENT
        elif score >= 4:
            track.quality = TrackQuality.HIGH
        elif score >= 3:
            track.quality = TrackQuality.GOOD
        elif score >= 2:
            track.quality = TrackQuality.FAIR
        elif score >= 1:
            track.quality = TrackQuality.POOR
        else:
            track.quality = TrackQuality.INVALID

    def coast_tracks(self, now: Optional[datetime] = None) -> None:
        """Coast all tracks without recent updates.

        Args:
            now: Current time
        """
        if now is None:
            now = datetime.now()

        for track in list(self._tracks.values()):
            if track.last_update is None:
                continue

            age = (now - track.last_update).total_seconds()

            if age > self.config.drop_time_sec:
                # Drop stale track
                del self._tracks[track.track_id]
            elif age > self.config.coast_time_sec:
                # Coast the track
                self._coast_track(track, now)

    def _coast_track(self, track: FusedTrack, now: datetime) -> None:
        """Coast a track (predict position).

        Args:
            track: Track to coast
            now: Current time
        """
        if track.last_update is None:
            return

        dt = (now - track.last_update).total_seconds()
        track.coasted_count += 1
        track.primary_source = TrackSource.PREDICTED

        # Predict position
        if track.ground_speed_kts > 0:
            distance_nm = (track.ground_speed_kts / 3600.0) * dt
            heading_rad = math.radians(track.heading_deg)

            dlat = distance_nm * math.cos(heading_rad) / 60.0
            dlon = distance_nm * math.sin(heading_rad) / (
                60.0 * math.cos(math.radians(track.latitude))
            )

            track.latitude += dlat
            track.longitude += dlon

        # Predict altitude
        if track.vertical_rate_fpm != 0:
            track.altitude_ft += (track.vertical_rate_fpm / 60.0) * dt

        # Degrade quality
        if track.quality.value > TrackQuality.POOR.value:
            track.quality = TrackQuality(track.quality.value - 1)

        # Increase accuracy uncertainty
        track.position_accuracy_m += dt * 10  # 10m/s uncertainty growth

    def _cleanup_pending(self) -> None:
        """Remove old pending reports."""
        now = datetime.now()
        self._pending_reports = [
            r for r in self._pending_reports
            if (now - r.timestamp).total_seconds() < 30.0
        ]

    def get_track(self, track_id: str) -> Optional[FusedTrack]:
        """Get track by ID.

        Args:
            track_id: Track identifier

        Returns:
            Track if found
        """
        return self._tracks.get(track_id)

    def get_track_by_icao(self, icao: str) -> Optional[FusedTrack]:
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

    def get_all_tracks(self) -> list[FusedTrack]:
        """Get all active tracks.

        Returns:
            List of non-stale tracks
        """
        return [t for t in self._tracks.values() if not t.is_stale]

    def get_tracks_by_quality(
        self,
        min_quality: TrackQuality = TrackQuality.FAIR
    ) -> list[FusedTrack]:
        """Get tracks meeting minimum quality.

        Args:
            min_quality: Minimum quality level

        Returns:
            List of qualifying tracks
        """
        return [
            t for t in self._tracks.values()
            if t.quality.value >= min_quality.value and not t.is_stale
        ]

    def get_statistics(self) -> dict:
        """Get fusion statistics.

        Returns:
            Dictionary with statistics
        """
        tracks = list(self._tracks.values())
        active = [t for t in tracks if not t.is_stale]
        coasting = [t for t in active if t.is_coasting]

        quality_counts = {}
        for q in TrackQuality:
            quality_counts[q.name] = len([t for t in active if t.quality == q])

        source_counts = {}
        for s in TrackSource:
            source_counts[s.value] = len([t for t in active if t.primary_source == s])

        return {
            "total_tracks": len(tracks),
            "active_tracks": len(active),
            "coasting_tracks": len(coasting),
            "stale_tracks": len(tracks) - len(active),
            "quality_counts": quality_counts,
            "source_counts": source_counts,
            "pending_reports": len(self._pending_reports),
        }


# Factory functions

def create_sensor_fusion(
    position_gate_nm: float = 3.0,
    coast_time_sec: float = 5.0,
) -> SensorFusion:
    """Create a sensor fusion processor.

    Args:
        position_gate_nm: Position correlation gate in nm
        coast_time_sec: Time before coasting

    Returns:
        Configured sensor fusion
    """
    config = FusionConfig(
        position_gate_nm=position_gate_nm,
        coast_time_sec=coast_time_sec,
    )
    return SensorFusion(config)


def create_adsb_report(
    sensor_id: str,
    icao_address: str,
    latitude: float,
    longitude: float,
    altitude_ft: float,
    ground_speed_kts: float,
    heading_deg: float,
    vertical_rate_fpm: float = 0.0,
    callsign: Optional[str] = None,
    squawk: Optional[str] = None,
    on_ground: bool = False,
    timestamp: Optional[datetime] = None,
) -> SensorReport:
    """Create an ADS-B sensor report.

    Args:
        sensor_id: Sensor identifier
        icao_address: Aircraft ICAO address
        latitude: Position latitude
        longitude: Position longitude
        altitude_ft: Altitude in feet
        ground_speed_kts: Ground speed in knots
        heading_deg: Track heading
        vertical_rate_fpm: Vertical rate in FPM
        callsign: Aircraft callsign
        squawk: Transponder code
        on_ground: Ground status
        timestamp: Report time

    Returns:
        ADS-B sensor report
    """
    return SensorReport(
        sensor_id=sensor_id,
        sensor_type=SensorType.ADSB,
        timestamp=timestamp or datetime.now(),
        latitude=latitude,
        longitude=longitude,
        altitude_ft=altitude_ft,
        ground_speed_kts=ground_speed_kts,
        heading_deg=heading_deg,
        vertical_rate_fpm=vertical_rate_fpm,
        icao_address=icao_address,
        callsign=callsign,
        squawk=squawk,
        position_accuracy_m=25.0,  # Typical ADS-B accuracy
        velocity_accuracy_kts=5.0,
        integrity=IntegrityLevel.HIGH,
        on_ground=on_ground,
    )


def create_radar_report(
    sensor_id: str,
    latitude: float,
    longitude: float,
    altitude_ft: Optional[float] = None,
    squawk: Optional[str] = None,
    psr_only: bool = False,
    timestamp: Optional[datetime] = None,
) -> SensorReport:
    """Create a radar sensor report.

    Args:
        sensor_id: Sensor identifier
        latitude: Position latitude
        longitude: Position longitude
        altitude_ft: Altitude (if SSR)
        squawk: Transponder code (if SSR)
        psr_only: True if PSR only (no SSR)
        timestamp: Report time

    Returns:
        Radar sensor report
    """
    sensor_type = SensorType.RADAR_PSR if psr_only else SensorType.RADAR_COMBINED

    return SensorReport(
        sensor_id=sensor_id,
        sensor_type=sensor_type,
        timestamp=timestamp or datetime.now(),
        latitude=latitude,
        longitude=longitude,
        altitude_ft=altitude_ft,
        squawk=squawk,
        position_accuracy_m=150.0 if psr_only else 100.0,
        integrity=IntegrityLevel.MEDIUM,
    )


def create_mlat_report(
    sensor_id: str,
    icao_address: str,
    latitude: float,
    longitude: float,
    altitude_ft: Optional[float] = None,
    squawk: Optional[str] = None,
    on_ground: bool = False,
    accuracy_m: float = 25.0,
    timestamp: Optional[datetime] = None,
) -> SensorReport:
    """Create an MLAT sensor report.

    Args:
        sensor_id: Sensor identifier
        icao_address: Aircraft ICAO address
        latitude: Position latitude
        longitude: Position longitude
        altitude_ft: Altitude
        squawk: Transponder code
        on_ground: Ground status
        accuracy_m: Position accuracy
        timestamp: Report time

    Returns:
        MLAT sensor report
    """
    return SensorReport(
        sensor_id=sensor_id,
        sensor_type=SensorType.MLAT,
        timestamp=timestamp or datetime.now(),
        latitude=latitude,
        longitude=longitude,
        altitude_ft=altitude_ft,
        icao_address=icao_address,
        squawk=squawk,
        position_accuracy_m=accuracy_m,
        integrity=IntegrityLevel.HIGH,
        on_ground=on_ground,
    )
