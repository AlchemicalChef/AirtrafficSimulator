"""Airport Surface Detection Equipment, Model X (ASDE-X) simulation.

Implements ASDE-X functionality for surface movement tracking per:
- FAA Order 7110.65 Chapter 3-1: General
- AC 120-57A: Surface Movement Guidance and Control System
- FAA ASDE-X technical specifications

ASDE-X provides:
- Multilateration and radar surface surveillance
- Data fusion from multiple sensors
- Target tracking and identification
- Safety logic for runway incursion prevention

The system integrates:
- Surface Movement Radar (SMR)
- Multilateration sensors
- ADS-B receivers
- Transponder interrogators
- Mode S data

References:
- FAA ASDE-X Product Description Document
- EUROCONTROL ASMGCS Operational Requirements
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Optional, Callable
from uuid import uuid4
import logging
import math
import random

logger = logging.getLogger(__name__)


class SensorType(Enum):
    """Types of ASDE-X sensors."""

    SMR = auto()  # Surface Movement Radar
    MLAT = auto()  # Multilateration
    ADSB = auto()  # ADS-B
    MODE_S = auto()  # Mode S interrogation
    MANUAL = auto()  # Manual entry


class TrackStatus(Enum):
    """Status of a tracked target."""

    TENTATIVE = auto()  # New track, not confirmed
    CONFIRMED = auto()  # Track confirmed by multiple sensors
    COASTING = auto()  # Track lost, using predicted position
    DROPPED = auto()  # Track dropped


class TargetClassification(Enum):
    """Classification of surface targets."""

    AIRCRAFT = auto()
    VEHICLE = auto()
    UNKNOWN = auto()
    CLUTTER = auto()  # False target


@dataclass
class SensorReport:
    """A single sensor measurement."""

    sensor_id: str
    sensor_type: SensorType
    timestamp: datetime

    # Position
    latitude: float
    longitude: float

    # Accuracy estimates (feet)
    position_accuracy_ft: float = 25.0

    # Optional data
    altitude_ft: Optional[float] = None
    ground_speed_kt: Optional[float] = None
    heading_deg: Optional[float] = None

    # Transponder data
    squawk: Optional[str] = None
    callsign: Optional[str] = None
    icao_address: Optional[str] = None

    # Quality
    signal_strength: float = 1.0  # 0-1


@dataclass
class FusedTrack:
    """A fused track combining multiple sensor reports.

    ASDE-X fuses data from multiple sensors to create
    a single, high-confidence track for each target.
    """

    track_id: str = field(default_factory=lambda: str(uuid4()))
    status: TrackStatus = TrackStatus.TENTATIVE

    # Identity
    callsign: Optional[str] = None
    icao_address: Optional[str] = None
    squawk: Optional[str] = None
    classification: TargetClassification = TargetClassification.UNKNOWN

    # Position (fused)
    latitude: float = 0.0
    longitude: float = 0.0
    altitude_ft: float = 0.0

    # Kinematics (filtered)
    ground_speed_kt: float = 0.0
    heading_deg: float = 0.0
    vertical_rate_fpm: float = 0.0

    # Track quality
    position_accuracy_ft: float = 50.0
    velocity_accuracy_kt: float = 5.0
    track_quality: float = 0.0  # 0-100

    # Timing
    first_seen: Optional[datetime] = None
    last_update: Optional[datetime] = None
    age_seconds: float = 0.0

    # Contributing sensors
    sensor_count: int = 0
    sensor_types: list[SensorType] = field(default_factory=list)

    # History (last N positions for smoothing)
    position_history: list[tuple[datetime, float, float]] = field(
        default_factory=list
    )

    # State flags
    on_runway: bool = False
    current_runway: Optional[str] = None
    is_moving: bool = False

    def update_age(self, current_time: datetime) -> None:
        """Update track age."""
        if self.last_update:
            self.age_seconds = (current_time - self.last_update).total_seconds()


@dataclass
class SensorConfig:
    """Configuration for an ASDE-X sensor."""

    sensor_id: str
    sensor_type: SensorType
    latitude: float
    longitude: float

    # Coverage
    range_nm: float = 3.0
    azimuth_coverage_deg: float = 360.0

    # Accuracy
    position_accuracy_ft: float = 25.0
    update_rate_hz: float = 1.0

    # Reliability
    detection_probability: float = 0.95
    false_alarm_rate: float = 0.01

    # Status
    is_operational: bool = True


class ASDEXProcessor:
    """ASDE-X data fusion and track management.

    Processes sensor reports and maintains fused tracks
    for all targets on the airport surface.
    """

    # Track management parameters
    TRACK_INITIATION_COUNT: int = 3  # Reports needed to confirm track
    COAST_TIME_SEC: float = 5.0  # Time before track coasts
    DROP_TIME_SEC: float = 15.0  # Time before track drops
    POSITION_HISTORY_SIZE: int = 10  # Positions to keep for filtering

    # Quality thresholds
    MIN_QUALITY_CONFIRMED: float = 50.0
    MOVING_THRESHOLD_KT: float = 2.0

    def __init__(self, airport: str):
        """Initialize ASDE-X processor.

        Args:
            airport: ICAO airport code
        """
        self.airport = airport

        # Sensors
        self.sensors: dict[str, SensorConfig] = {}

        # Tracks
        self.tracks: dict[str, FusedTrack] = {}
        self.pending_tracks: dict[str, list[SensorReport]] = {}

        # Association parameters
        self.association_gate_ft: float = 100.0  # Max distance for association

        # Callbacks
        self._on_new_track: list[Callable[[FusedTrack], None]] = []
        self._on_track_update: list[Callable[[FusedTrack], None]] = []
        self._on_track_drop: list[Callable[[FusedTrack], None]] = []

        # Statistics
        self.total_reports_processed: int = 0
        self.total_tracks_initiated: int = 0
        self.total_tracks_dropped: int = 0

    def add_sensor(self, config: SensorConfig) -> None:
        """Add a sensor to the system.

        Args:
            config: Sensor configuration
        """
        self.sensors[config.sensor_id] = config
        logger.info(
            f"ASDE-X: Added sensor {config.sensor_id} "
            f"({config.sensor_type.name}) at {self.airport}"
        )

    def on_new_track(self, callback: Callable[[FusedTrack], None]) -> None:
        """Register callback for new tracks."""
        self._on_new_track.append(callback)

    def on_track_update(self, callback: Callable[[FusedTrack], None]) -> None:
        """Register callback for track updates."""
        self._on_track_update.append(callback)

    def on_track_drop(self, callback: Callable[[FusedTrack], None]) -> None:
        """Register callback for dropped tracks."""
        self._on_track_drop.append(callback)

    def process_report(
        self,
        report: SensorReport,
        current_time: datetime
    ) -> Optional[FusedTrack]:
        """Process a sensor report.

        Args:
            report: Sensor measurement
            current_time: Current time

        Returns:
            Updated or new track if applicable
        """
        self.total_reports_processed += 1

        # Check sensor validity
        sensor = self.sensors.get(report.sensor_id)
        if not sensor or not sensor.is_operational:
            return None

        # Try to associate with existing track
        associated_track = self._associate_report(report)

        if associated_track:
            # Update existing track
            self._update_track(associated_track, report, current_time)
            return associated_track
        else:
            # Try to initiate new track
            return self._initiate_track(report, current_time)

    def _associate_report(self, report: SensorReport) -> Optional[FusedTrack]:
        """Try to associate report with existing track.

        Uses position and identity for association.
        """
        best_match: Optional[FusedTrack] = None
        best_distance = float('inf')

        for track in self.tracks.values():
            if track.status == TrackStatus.DROPPED:
                continue

            # Check identity match first
            if report.callsign and track.callsign:
                if report.callsign == track.callsign:
                    return track

            if report.icao_address and track.icao_address:
                if report.icao_address == track.icao_address:
                    return track

            # Check position gate
            distance = self._calculate_distance_ft(
                report.latitude, report.longitude,
                track.latitude, track.longitude
            )

            if distance < self.association_gate_ft and distance < best_distance:
                best_match = track
                best_distance = distance

        return best_match

    def _update_track(
        self,
        track: FusedTrack,
        report: SensorReport,
        current_time: datetime
    ) -> None:
        """Update track with new report."""
        # Update identity if available
        if report.callsign and not track.callsign:
            track.callsign = report.callsign
        if report.icao_address and not track.icao_address:
            track.icao_address = report.icao_address
        if report.squawk:
            track.squawk = report.squawk

        # Add to position history
        track.position_history.append(
            (current_time, report.latitude, report.longitude)
        )
        if len(track.position_history) > self.POSITION_HISTORY_SIZE:
            track.position_history.pop(0)

        # Calculate smoothed position (simple averaging)
        if len(track.position_history) >= 2:
            # Use last few positions
            recent = track.position_history[-3:]
            avg_lat = sum(p[1] for p in recent) / len(recent)
            avg_lon = sum(p[2] for p in recent) / len(recent)

            # Weight toward new measurement
            track.latitude = 0.7 * report.latitude + 0.3 * avg_lat
            track.longitude = 0.7 * report.longitude + 0.3 * avg_lon
        else:
            track.latitude = report.latitude
            track.longitude = report.longitude

        # Update kinematics
        if report.ground_speed_kt is not None:
            track.ground_speed_kt = report.ground_speed_kt
        if report.heading_deg is not None:
            track.heading_deg = report.heading_deg
        if report.altitude_ft is not None:
            track.altitude_ft = report.altitude_ft

        # Calculate speed from position history if not provided
        if report.ground_speed_kt is None and len(track.position_history) >= 2:
            speed = self._estimate_speed(track.position_history)
            track.ground_speed_kt = speed

        # Update status flags
        track.is_moving = track.ground_speed_kt > self.MOVING_THRESHOLD_KT

        # Update quality
        if report.sensor_type not in track.sensor_types:
            track.sensor_types.append(report.sensor_type)
        track.sensor_count = len(track.sensor_types)
        track.position_accuracy_ft = min(
            track.position_accuracy_ft,
            report.position_accuracy_ft
        )

        # Calculate track quality (0-100)
        track.track_quality = min(100, (
            20 * track.sensor_count +
            30 * (1 - track.age_seconds / 10) +
            20 * (1 - track.position_accuracy_ft / 100) +
            30 * (1 if track.callsign else 0)
        ))

        # Update timing
        track.last_update = current_time
        track.age_seconds = 0

        # Confirm track if quality sufficient
        if track.status == TrackStatus.TENTATIVE:
            if track.track_quality >= self.MIN_QUALITY_CONFIRMED:
                track.status = TrackStatus.CONFIRMED
                logger.info(
                    f"ASDE-X: Track {track.track_id[:8]} confirmed "
                    f"({track.callsign or 'unknown'})"
                )

        # Restore coasting track
        if track.status == TrackStatus.COASTING:
            track.status = TrackStatus.CONFIRMED

        # Emit update callback
        for callback in self._on_track_update:
            callback(track)

    def _initiate_track(
        self,
        report: SensorReport,
        current_time: datetime
    ) -> Optional[FusedTrack]:
        """Try to initiate a new track."""
        # Create unique key for pending track grouping
        key = f"{report.latitude:.5f}_{report.longitude:.5f}"

        if report.callsign:
            key = report.callsign
        elif report.icao_address:
            key = report.icao_address

        # Add to pending tracks
        if key not in self.pending_tracks:
            self.pending_tracks[key] = []

        self.pending_tracks[key].append(report)

        # Check if we have enough reports to initiate
        if len(self.pending_tracks[key]) >= self.TRACK_INITIATION_COUNT:
            reports = self.pending_tracks[key]

            # Create new track
            track = FusedTrack(
                callsign=report.callsign,
                icao_address=report.icao_address,
                squawk=report.squawk,
                latitude=report.latitude,
                longitude=report.longitude,
                altitude_ft=report.altitude_ft or 0.0,
                ground_speed_kt=report.ground_speed_kt or 0.0,
                heading_deg=report.heading_deg or 0.0,
                first_seen=reports[0].timestamp,
                last_update=current_time,
                sensor_types=[report.sensor_type],
                sensor_count=1,
                status=TrackStatus.TENTATIVE,
            )

            # Classify target
            if report.callsign:
                track.classification = TargetClassification.AIRCRAFT
            else:
                track.classification = TargetClassification.UNKNOWN

            # Add position history
            for r in reports:
                track.position_history.append(
                    (r.timestamp, r.latitude, r.longitude)
                )

            # Store track
            self.tracks[track.track_id] = track
            self.total_tracks_initiated += 1

            # Clean up pending
            del self.pending_tracks[key]

            logger.info(
                f"ASDE-X: New track {track.track_id[:8]} initiated "
                f"({track.callsign or 'unknown'})"
            )

            # Emit callback
            for callback in self._on_new_track:
                callback(track)

            return track

        return None

    def tick(self, current_time: datetime) -> None:
        """Process one cycle - update ages and handle coasting/dropping."""
        tracks_to_drop = []

        for track_id, track in self.tracks.items():
            if track.status == TrackStatus.DROPPED:
                tracks_to_drop.append(track_id)
                continue

            # Update age
            track.update_age(current_time)

            # Check for coasting
            if track.age_seconds > self.COAST_TIME_SEC:
                if track.status == TrackStatus.CONFIRMED:
                    track.status = TrackStatus.COASTING
                    logger.debug(
                        f"ASDE-X: Track {track_id[:8]} coasting "
                        f"(age {track.age_seconds:.1f}s)"
                    )

            # Check for dropping
            if track.age_seconds > self.DROP_TIME_SEC:
                track.status = TrackStatus.DROPPED
                self.total_tracks_dropped += 1
                logger.info(
                    f"ASDE-X: Track {track_id[:8]} dropped "
                    f"({track.callsign or 'unknown'})"
                )

                for callback in self._on_track_drop:
                    callback(track)

                tracks_to_drop.append(track_id)

            # Predict position for coasting tracks
            if track.status == TrackStatus.COASTING and track.is_moving:
                self._predict_position(track, track.age_seconds)

        # Remove dropped tracks
        for track_id in tracks_to_drop:
            if track_id in self.tracks:
                del self.tracks[track_id]

        # Clean old pending tracks
        self._clean_pending_tracks(current_time)

    def _predict_position(self, track: FusedTrack, delta_sec: float) -> None:
        """Predict track position based on last known velocity."""
        if track.ground_speed_kt <= 0:
            return

        # Calculate displacement
        distance_nm = (track.ground_speed_kt * delta_sec) / 3600.0
        heading_rad = math.radians(track.heading_deg)

        # Update position
        nm_per_deg_lat = 60.0
        nm_per_deg_lon = 60.0 * math.cos(math.radians(track.latitude))

        delta_lat = (distance_nm * math.cos(heading_rad)) / nm_per_deg_lat
        delta_lon = (distance_nm * math.sin(heading_rad)) / nm_per_deg_lon

        track.latitude += delta_lat
        track.longitude += delta_lon

        # Increase position uncertainty
        track.position_accuracy_ft += delta_sec * 10  # 10 ft/sec growth

    def _clean_pending_tracks(self, current_time: datetime) -> None:
        """Remove old pending track initiations."""
        keys_to_remove = []
        max_age = 10.0  # 10 seconds max for pending

        for key, reports in self.pending_tracks.items():
            if reports:
                age = (current_time - reports[-1].timestamp).total_seconds()
                if age > max_age:
                    keys_to_remove.append(key)

        for key in keys_to_remove:
            del self.pending_tracks[key]

    def _calculate_distance_ft(
        self,
        lat1: float, lon1: float,
        lat2: float, lon2: float
    ) -> float:
        """Calculate distance between two points in feet."""
        nm_per_deg_lat = 60.0
        nm_per_deg_lon = 60.0 * math.cos(math.radians(lat1))

        delta_lat = (lat2 - lat1) * nm_per_deg_lat
        delta_lon = (lon2 - lon1) * nm_per_deg_lon

        distance_nm = math.sqrt(delta_lat**2 + delta_lon**2)
        return distance_nm * 6076.12

    def _estimate_speed(
        self,
        history: list[tuple[datetime, float, float]]
    ) -> float:
        """Estimate speed from position history."""
        if len(history) < 2:
            return 0.0

        # Use first and last positions
        t1, lat1, lon1 = history[0]
        t2, lat2, lon2 = history[-1]

        delta_t = (t2 - t1).total_seconds()
        if delta_t <= 0:
            return 0.0

        distance_ft = self._calculate_distance_ft(lat1, lon1, lat2, lon2)
        distance_nm = distance_ft / 6076.12

        speed_kt = (distance_nm / delta_t) * 3600
        return speed_kt

    def get_track(self, callsign: str) -> Optional[FusedTrack]:
        """Get track by callsign.

        Args:
            callsign: Aircraft callsign

        Returns:
            Track if found
        """
        for track in self.tracks.values():
            if track.callsign == callsign:
                return track
        return None

    def get_tracks_in_area(
        self,
        center_lat: float,
        center_lon: float,
        radius_ft: float
    ) -> list[FusedTrack]:
        """Get all tracks within a radius.

        Args:
            center_lat: Center latitude
            center_lon: Center longitude
            radius_ft: Radius in feet

        Returns:
            List of tracks in area
        """
        result = []
        for track in self.tracks.values():
            if track.status == TrackStatus.DROPPED:
                continue

            distance = self._calculate_distance_ft(
                center_lat, center_lon,
                track.latitude, track.longitude
            )

            if distance <= radius_ft:
                result.append(track)

        return result

    def get_all_tracks(self) -> list[FusedTrack]:
        """Get all active tracks.

        Returns:
            List of active tracks
        """
        return [
            t for t in self.tracks.values()
            if t.status != TrackStatus.DROPPED
        ]

    def get_statistics(self) -> dict:
        """Get ASDE-X processor statistics.

        Returns:
            Statistics dictionary
        """
        active_tracks = [
            t for t in self.tracks.values()
            if t.status != TrackStatus.DROPPED
        ]

        return {
            "airport": self.airport,
            "sensors_configured": len(self.sensors),
            "sensors_operational": sum(
                1 for s in self.sensors.values() if s.is_operational
            ),
            "total_reports_processed": self.total_reports_processed,
            "active_tracks": len(active_tracks),
            "confirmed_tracks": sum(
                1 for t in active_tracks
                if t.status == TrackStatus.CONFIRMED
            ),
            "coasting_tracks": sum(
                1 for t in active_tracks
                if t.status == TrackStatus.COASTING
            ),
            "total_tracks_initiated": self.total_tracks_initiated,
            "total_tracks_dropped": self.total_tracks_dropped,
            "pending_initiations": len(self.pending_tracks),
        }


class ASDEXSimulator:
    """Simulates ASDE-X sensor reports for testing.

    Generates realistic sensor reports based on aircraft
    positions, with configurable accuracy and reliability.
    """

    def __init__(self, processor: ASDEXProcessor):
        """Initialize simulator.

        Args:
            processor: ASDE-X processor to send reports to
        """
        self.processor = processor

    def simulate_aircraft_report(
        self,
        callsign: str,
        latitude: float,
        longitude: float,
        altitude_ft: float,
        ground_speed_kt: float,
        heading_deg: float,
        squawk: str,
        current_time: datetime,
        add_noise: bool = True
    ) -> list[SensorReport]:
        """Simulate sensor reports for an aircraft.

        Args:
            callsign: Aircraft callsign
            latitude: True latitude
            longitude: True longitude
            altitude_ft: True altitude
            ground_speed_kt: True ground speed
            heading_deg: True heading
            squawk: Transponder code
            current_time: Current time
            add_noise: Add position noise

        Returns:
            List of generated reports
        """
        reports = []

        for sensor_id, sensor in self.processor.sensors.items():
            if not sensor.is_operational:
                continue

            # Check if aircraft is in sensor coverage
            distance_nm = self._calculate_distance_nm(
                sensor.latitude, sensor.longitude,
                latitude, longitude
            )

            if distance_nm > sensor.range_nm:
                continue

            # Check detection probability
            if random.random() > sensor.detection_probability:
                continue

            # Add position noise if requested
            if add_noise:
                noise_ft = random.gauss(0, sensor.position_accuracy_ft)
                noise_nm = noise_ft / 6076.12
                nm_per_deg = 60.0 * math.cos(math.radians(latitude))

                noisy_lat = latitude + random.gauss(0, noise_nm / 60.0)
                noisy_lon = longitude + random.gauss(0, noise_nm / nm_per_deg)
            else:
                noisy_lat = latitude
                noisy_lon = longitude

            # Create report
            report = SensorReport(
                sensor_id=sensor_id,
                sensor_type=sensor.sensor_type,
                timestamp=current_time,
                latitude=noisy_lat,
                longitude=noisy_lon,
                altitude_ft=altitude_ft,
                ground_speed_kt=ground_speed_kt,
                heading_deg=heading_deg,
                squawk=squawk,
                callsign=callsign if sensor.sensor_type != SensorType.SMR else None,
                position_accuracy_ft=sensor.position_accuracy_ft,
            )

            reports.append(report)

            # Process the report
            self.processor.process_report(report, current_time)

        return reports

    def _calculate_distance_nm(
        self,
        lat1: float, lon1: float,
        lat2: float, lon2: float
    ) -> float:
        """Calculate distance in nautical miles."""
        nm_per_deg_lat = 60.0
        nm_per_deg_lon = 60.0 * math.cos(math.radians(lat1))

        delta_lat = (lat2 - lat1) * nm_per_deg_lat
        delta_lon = (lon2 - lon1) * nm_per_deg_lon

        return math.sqrt(delta_lat**2 + delta_lon**2)


def create_asde_x_processor(airport: str) -> ASDEXProcessor:
    """Factory function to create an ASDE-X processor.

    Args:
        airport: ICAO airport code

    Returns:
        Configured ASDEXProcessor
    """
    return ASDEXProcessor(airport=airport)


def create_sensor_config(
    sensor_id: str,
    sensor_type: SensorType,
    latitude: float,
    longitude: float,
    range_nm: float = 3.0
) -> SensorConfig:
    """Factory function to create a sensor configuration.

    Args:
        sensor_id: Sensor identifier
        sensor_type: Type of sensor
        latitude: Sensor latitude
        longitude: Sensor longitude
        range_nm: Coverage range

    Returns:
        Configured SensorConfig
    """
    accuracy = {
        SensorType.SMR: 50.0,
        SensorType.MLAT: 25.0,
        SensorType.ADSB: 30.0,
        SensorType.MODE_S: 35.0,
        SensorType.MANUAL: 100.0,
    }

    return SensorConfig(
        sensor_id=sensor_id,
        sensor_type=sensor_type,
        latitude=latitude,
        longitude=longitude,
        range_nm=range_nm,
        position_accuracy_ft=accuracy.get(sensor_type, 50.0),
    )


def create_asde_x_simulator(processor: ASDEXProcessor) -> ASDEXSimulator:
    """Factory function to create an ASDE-X simulator.

    Args:
        processor: ASDE-X processor

    Returns:
        Configured ASDEXSimulator
    """
    return ASDEXSimulator(processor=processor)
