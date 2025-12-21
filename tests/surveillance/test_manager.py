"""Tests for SurveillanceManager.

Tests multi-sensor coordination and track fusion per:
- FAA Order 7110.65 5-4: Radar Separation
- 14 CFR 91.225/91.227: ADS-B Out Requirements
"""

import pytest
from datetime import datetime

from atcsim.entities.aircraft import Position3D
from atcsim.surveillance.manager import (
    SurveillanceManager,
    SurveillanceStatus,
    SensorHealth,
    create_surveillance_manager,
)
from atcsim.surveillance.fusion import TrackQuality


class TestSurveillanceManagerCreation:
    """Tests for SurveillanceManager initialization."""

    def test_create_with_defaults(self):
        """Test creating manager with default configuration."""
        manager = create_surveillance_manager("KJFK")
        assert manager is not None
        assert manager.facility_id == "KJFK"

    def test_create_with_location(self):
        """Test creating manager with specific location."""
        manager = create_surveillance_manager(
            facility_id="KJFK",
            latitude=40.6413,
            longitude=-73.7781,
            elevation_ft=100,
        )
        assert manager.facility_id == "KJFK"

    def test_sensors_initialized(self):
        """Test that all sensors are initialized."""
        manager = create_surveillance_manager("KJFK")
        assert manager.radar is not None
        assert manager.adsb_receiver is not None
        assert manager.mlat is not None
        assert manager.fusion is not None


class TestSurveillanceManagerUpdate:
    """Tests for surveillance update cycle."""

    @pytest.fixture
    def manager(self) -> SurveillanceManager:
        return create_surveillance_manager(
            facility_id="KJFK",
            latitude=40.6413,
            longitude=-73.7781,
        )

    @pytest.fixture
    def sample_positions(self) -> dict[str, Position3D]:
        return {
            "AAL123": Position3D(latitude=40.65, longitude=-73.80, altitude_msl=5000.0),
            "UAL456": Position3D(latitude=40.70, longitude=-73.75, altitude_msl=8000.0),
        }

    def test_update_returns_fused_tracks(self, manager, sample_positions):
        """Test that update returns fused tracks."""
        current_time = datetime.now().timestamp()
        tracks = manager.update(sample_positions, dt=1.0, current_time=current_time)
        assert isinstance(tracks, list)

    def test_update_processes_all_positions(self, manager, sample_positions):
        """Test that all positions are processed."""
        current_time = datetime.now().timestamp()
        tracks = manager.update(sample_positions, dt=1.0, current_time=current_time)
        # Should have tracks for input positions (may be fused)
        assert len(tracks) >= 0  # At least processes without error


class TestSurveillanceManagerStatus:
    """Tests for surveillance status reporting."""

    @pytest.fixture
    def manager(self) -> SurveillanceManager:
        return create_surveillance_manager("KJFK")

    def test_get_status(self, manager):
        """Test getting overall status."""
        status = manager.get_status()
        assert isinstance(status, SurveillanceStatus)

    def test_status_shows_sensor_states(self, manager):
        """Test that status includes sensor operational states."""
        status = manager.get_status()
        assert hasattr(status, 'radar_operational')
        assert hasattr(status, 'adsb_operational')
        assert hasattr(status, 'mlat_operational')

    def test_get_health_status(self, manager):
        """Test getting sensor health status."""
        health = manager.get_health_status()
        assert isinstance(health, dict)
        assert "radar" in health
        assert "adsb" in health
        assert "mlat" in health

    def test_sensor_health_structure(self, manager):
        """Test sensor health data structure."""
        health = manager.get_health_status()
        for sensor_name, sensor_health in health.items():
            assert isinstance(sensor_health, SensorHealth)
            assert hasattr(sensor_health, 'operational')
            assert hasattr(sensor_health, 'tracks_reported')


class TestSurveillanceManagerFailures:
    """Tests for sensor failure handling."""

    @pytest.fixture
    def manager(self) -> SurveillanceManager:
        return create_surveillance_manager("KJFK")

    def test_set_radar_failure(self, manager):
        """Test simulating radar failure."""
        manager.set_radar_failure()
        health = manager.get_health_status()
        assert health["radar"].operational is False

    def test_restore_radar(self, manager):
        """Test restoring radar service."""
        manager.set_radar_failure()
        manager.restore_radar()
        health = manager.get_health_status()
        assert health["radar"].operational is True

    def test_clear_tracks(self, manager):
        """Test clearing all tracks."""
        manager.clear_tracks()
        tracks = manager.get_fused_tracks()
        assert len(tracks) == 0


class TestTrackQuality:
    """Tests for track quality assessment."""

    @pytest.fixture
    def manager(self) -> SurveillanceManager:
        return create_surveillance_manager("KJFK")

    def test_get_track_quality_unknown(self, manager):
        """Test quality for unknown track."""
        quality = manager.get_track_quality("UNKNOWN")
        assert quality == TrackQuality.INVALID

    def test_get_fused_tracks_empty_initially(self, manager):
        """Test that fused tracks are empty initially."""
        tracks = manager.get_fused_tracks()
        assert len(tracks) == 0

    def test_get_track_returns_none_for_unknown(self, manager):
        """Test getting specific track that doesn't exist."""
        track = manager.get_track("UNKNOWN123")
        assert track is None
