"""Surveillance system manager for coordinating multiple sensors.

Orchestrates radar, ADS-B, MLAT, and sensor fusion to provide
unified surveillance coverage for ATC facilities.

Regulatory references:
- FAA Order 7110.65 5-4: Radar Separation
- 14 CFR 91.225/91.227: ADS-B Out Requirements
- FAA Order 7110.65 5-5: Non-Radar Separation
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

from atcsim.entities.aircraft import Position3D
from atcsim.surveillance.radar import (
    SurveillanceRadar,
    RadarTrack,
    create_terminal_radar,
)
from atcsim.surveillance.ads_b import (
    ADSBReceiver,
    create_adsb_receiver,
)
from atcsim.surveillance.mlat import (
    MLATSystem,
    MLATTrack,
    create_surface_mlat_system,
)
from atcsim.surveillance.fusion import (
    SensorFusion,
    FusedTrack,
    SensorReport,
    SensorType,
    TrackQuality,
    create_sensor_fusion,
    create_adsb_report,
    create_radar_report,
    create_mlat_report,
)

logger = logging.getLogger(__name__)


@dataclass
class SensorHealth:
    """Health status of a surveillance sensor."""

    sensor_id: str
    sensor_type: SensorType
    operational: bool = True
    degraded: bool = False
    last_update_time: float = 0.0
    tracks_reported: int = 0
    error_count: int = 0


@dataclass
class SurveillanceStatus:
    """Overall surveillance system status."""

    radar_operational: bool = True
    adsb_operational: bool = True
    mlat_operational: bool = True
    fusion_operational: bool = True
    total_tracks: int = 0
    fused_tracks: int = 0
    sensor_health: dict[str, SensorHealth] = field(default_factory=dict)


class SurveillanceManager:
    """
    Coordinates multiple surveillance sources for an ATC facility.

    Manages radar, ADS-B, and MLAT sensors, fusing their data into
    unified tracks for controller use.

    Features:
    - Multi-sensor coordination
    - Track fusion and correlation
    - Sensor health monitoring
    - Fallback to reduced surveillance capability

    Example:
        >>> manager = create_surveillance_manager("KJFK")
        >>> positions = {"AAL123": Position3D(...), "UAL456": Position3D(...)}
        >>> tracks = manager.update(positions, dt=1.0, current_time=12345.0)
        >>> for track in tracks:
        ...     print(f"{track.callsign}: {track.quality.name}")

    Attributes:
        facility_id: Facility identifier
        radar: Primary/secondary surveillance radar
        adsb_receiver: ADS-B ground receiver
        mlat: Multilateration system
        fusion: Sensor fusion engine
    """

    def __init__(
        self,
        facility_id: str,
        radar: Optional[SurveillanceRadar] = None,
        adsb_receiver: Optional[ADSBReceiver] = None,
        mlat: Optional[MLATSystem] = None,
        fusion: Optional[SensorFusion] = None,
    ):
        """
        Initialize surveillance manager.

        Args:
            facility_id: Facility identifier (e.g., "KJFK", "N90")
            radar: Pre-configured radar (creates terminal radar if None)
            adsb_receiver: Pre-configured ADS-B receiver
            mlat: Pre-configured MLAT system
            fusion: Pre-configured sensor fusion engine
        """
        self.facility_id = facility_id

        # Initialize sensors with defaults if not provided
        self.radar = radar or create_terminal_radar(
            name=f"{facility_id}_ASR",
            latitude=0.0,
            longitude=0.0,
            elevation_ft=100,
        )
        self.adsb_receiver = adsb_receiver or create_adsb_receiver(
            latitude=0.0,
            longitude=0.0,
            altitude_ft=100,
        )
        self.mlat = mlat or create_surface_mlat_system(
            system_id=f"{facility_id}_MLAT",
        )
        self.fusion = fusion or create_sensor_fusion()

        # Track storage
        self._fused_tracks: dict[str, FusedTrack] = {}
        self._radar_tracks: dict[str, RadarTrack] = {}
        self._mlat_tracks: dict[str, MLATTrack] = {}

        # Sensor health tracking
        self._sensor_health: dict[str, SensorHealth] = {}
        self._initialize_sensor_health()

        # Update counters
        self._update_count = 0
        self._last_update_time = 0.0

        logger.info(f"SurveillanceManager initialized for {facility_id}")

    def _initialize_sensor_health(self) -> None:
        """Initialize health tracking for all sensors."""
        self._sensor_health["radar"] = SensorHealth(
            sensor_id=f"{self.facility_id}_ASR",
            sensor_type=SensorType.RADAR_COMBINED,
        )
        self._sensor_health["adsb"] = SensorHealth(
            sensor_id=f"{self.facility_id}_ADSB",
            sensor_type=SensorType.ADSB,
        )
        self._sensor_health["mlat"] = SensorHealth(
            sensor_id=f"{self.facility_id}_MLAT",
            sensor_type=SensorType.MLAT,
        )

    def update(
        self,
        aircraft_positions: dict[str, Position3D],
        dt: float,
        current_time: float,
    ) -> list[FusedTrack]:
        """
        Update all sensors and fuse tracks.

        Processes position data through all surveillance sensors and
        fuses the results into unified tracks.

        Args:
            aircraft_positions: Dictionary of callsign -> Position3D
            dt: Time delta since last update (seconds)
            current_time: Current simulation time (epoch seconds)

        Returns:
            List of fused tracks from all sensors
        """
        self._update_count += 1
        self._last_update_time = current_time

        # Collect sensor reports
        all_reports: list[SensorReport] = []

        # Update radar
        try:
            radar_tracks = self._update_radar(aircraft_positions, current_time)
            for track in radar_tracks:
                report = create_radar_report(
                    radar_id=self.radar.radar_id,
                    track=track,
                    timestamp=current_time,
                )
                all_reports.append(report)
            self._sensor_health["radar"].tracks_reported = len(radar_tracks)
            self._sensor_health["radar"].last_update_time = current_time
        except Exception as e:
            logger.error(f"Radar update error: {e}")
            self._sensor_health["radar"].error_count += 1

        # Update ADS-B
        try:
            adsb_reports = self._update_adsb(aircraft_positions, current_time)
            all_reports.extend(adsb_reports)
            self._sensor_health["adsb"].tracks_reported = len(adsb_reports)
            self._sensor_health["adsb"].last_update_time = current_time
        except Exception as e:
            logger.error(f"ADS-B update error: {e}")
            self._sensor_health["adsb"].error_count += 1

        # Update MLAT (for surface targets)
        try:
            mlat_reports = self._update_mlat(aircraft_positions, current_time)
            all_reports.extend(mlat_reports)
            self._sensor_health["mlat"].tracks_reported = len(mlat_reports)
            self._sensor_health["mlat"].last_update_time = current_time
        except Exception as e:
            logger.error(f"MLAT update error: {e}")
            self._sensor_health["mlat"].error_count += 1

        # Fuse all reports
        try:
            fused_tracks = self.fusion.process_reports(all_reports)
            self._fused_tracks = {t.track_id: t for t in fused_tracks}
        except Exception as e:
            logger.error(f"Fusion error: {e}")
            fused_tracks = list(self._fused_tracks.values())

        return fused_tracks

    def _update_radar(
        self,
        positions: dict[str, Position3D],
        current_time: float,
    ) -> list[RadarTrack]:
        """Update radar with current positions."""
        from datetime import datetime

        # Convert positions to target dictionaries for radar processing
        targets = []
        for callsign, position in positions.items():
            target = {
                'callsign': callsign,
                'latitude': position.latitude,
                'longitude': position.longitude,
                'altitude_ft': position.altitude_msl,
                'transponder_on': True,
                'squawk': '1200',
            }
            targets.append(target)

        # Process targets through radar
        now = datetime.fromtimestamp(current_time)
        self.radar.process_targets(targets, now)

        # Return current tracks
        return list(self.radar._tracks.values())

    def _update_adsb(
        self,
        positions: dict[str, Position3D],
        current_time: float,
    ) -> list[SensorReport]:
        """Update ADS-B receiver with current positions."""
        from datetime import datetime

        reports = []
        timestamp = datetime.fromtimestamp(current_time)

        for callsign, position in positions.items():
            # Generate ICAO address from callsign (simplified)
            icao_address = hex(hash(callsign) & 0xFFFFFF)[2:].upper().zfill(6)

            report = create_adsb_report(
                sensor_id=f"{self.facility_id}_ADSB",
                icao_address=icao_address,
                latitude=position.latitude,
                longitude=position.longitude,
                altitude_ft=position.altitude_msl,
                ground_speed_kts=0.0,  # Would come from aircraft state
                heading_deg=0.0,  # Would come from aircraft state
                callsign=callsign,
                on_ground=position.altitude_msl < 100,
                timestamp=timestamp,
            )
            reports.append(report)
        return reports

    def _update_mlat(
        self,
        positions: dict[str, Position3D],
        current_time: float,
    ) -> list[SensorReport]:
        """Update MLAT for surface positions."""
        from datetime import datetime

        reports = []
        timestamp = datetime.fromtimestamp(current_time)

        for callsign, position in positions.items():
            # MLAT primarily for surface (low altitude)
            if position.altitude_msl < 1000:  # Surface operations
                # Generate ICAO address from callsign
                icao_address = hex(hash(callsign) & 0xFFFFFF)[2:].upper().zfill(6)

                report = create_mlat_report(
                    sensor_id=f"{self.facility_id}_MLAT",
                    icao_address=icao_address,
                    latitude=position.latitude,
                    longitude=position.longitude,
                    altitude_ft=position.altitude_msl,
                    on_ground=position.altitude_msl < 100,
                    timestamp=timestamp,
                )
                reports.append(report)
        return reports

    def get_fused_tracks(self) -> list[FusedTrack]:
        """Get all current fused tracks."""
        return list(self._fused_tracks.values())

    def get_track(self, callsign: str) -> Optional[FusedTrack]:
        """Get fused track for a specific callsign."""
        return self._fused_tracks.get(callsign)

    def get_track_quality(self, callsign: str) -> TrackQuality:
        """
        Get track quality for separation decisions.

        Higher quality tracks allow for reduced separation standards.

        Args:
            callsign: Aircraft callsign

        Returns:
            TrackQuality indicating track reliability
        """
        track = self._fused_tracks.get(callsign)
        if track:
            return track.quality
        return TrackQuality.INVALID

    def get_status(self) -> SurveillanceStatus:
        """Get overall surveillance system status."""
        return SurveillanceStatus(
            radar_operational=self._sensor_health["radar"].operational,
            adsb_operational=self._sensor_health["adsb"].operational,
            mlat_operational=self._sensor_health["mlat"].operational,
            fusion_operational=True,
            total_tracks=len(self._radar_tracks) + len(self._mlat_tracks),
            fused_tracks=len(self._fused_tracks),
            sensor_health=self._sensor_health.copy(),
        )

    def get_health_status(self) -> dict[str, SensorHealth]:
        """Get health status of all sensors."""
        return self._sensor_health.copy()

    def set_radar_failure(self) -> None:
        """Simulate radar failure."""
        self._sensor_health["radar"].operational = False
        logger.warning(f"{self.facility_id}: RADAR FAILURE")

    def restore_radar(self) -> None:
        """Restore radar service."""
        self._sensor_health["radar"].operational = True
        self._sensor_health["radar"].error_count = 0
        logger.info(f"{self.facility_id}: Radar service restored")

    def clear_tracks(self) -> None:
        """Clear all tracked targets."""
        self._fused_tracks.clear()
        self._radar_tracks.clear()
        self._mlat_tracks.clear()
        # Clear fusion tracks via internal access
        if hasattr(self.fusion, '_tracks'):
            self.fusion._tracks.clear()
        logger.debug(f"{self.facility_id}: All tracks cleared")


def create_surveillance_manager(
    facility_id: str,
    latitude: float = 0.0,
    longitude: float = 0.0,
    elevation_ft: float = 100.0,
) -> SurveillanceManager:
    """
    Factory function to create a surveillance manager.

    Args:
        facility_id: Facility identifier
        latitude: Radar/receiver latitude
        longitude: Radar/receiver longitude
        elevation_ft: Site elevation in feet

    Returns:
        Configured SurveillanceManager

    Example:
        >>> manager = create_surveillance_manager("KJFK", 40.6413, -73.7781)
        >>> # Manager is ready with default sensors
    """
    radar = create_terminal_radar(
        name=f"{facility_id}_ASR",
        latitude=latitude,
        longitude=longitude,
        elevation_ft=elevation_ft,
    )
    adsb = create_adsb_receiver(
        latitude=latitude,
        longitude=longitude,
        altitude_ft=elevation_ft,
    )
    mlat = create_surface_mlat_system(
        system_id=f"{facility_id}_MLAT",
    )
    fusion = create_sensor_fusion()

    return SurveillanceManager(
        facility_id=facility_id,
        radar=radar,
        adsb_receiver=adsb,
        mlat=mlat,
        fusion=fusion,
    )
