"""Multilateration (MLAT) surveillance system simulation.

Multilateration determines aircraft position by measuring the Time
Difference of Arrival (TDOA) of transponder signals at multiple
ground receiving stations.

System Requirements:
- Minimum 3 receivers for 2D position (surface)
- Minimum 4 receivers for 3D position (airborne)
- Receivers must have accurate time synchronization (GPS)

Applications:
- Airport surface surveillance (ASDE-X/ASSC component)
- Wide area multilateration (WAM) for en-route
- Gap-filler coverage for radar blind spots

Accuracy:
- Typically 7.5m (surface) to 50m (wide area)
- Depends on geometry (GDOP) and time sync accuracy

References:
    - EUROCAE ED-117 - MLAT MOPS
    - ICAO Doc 9924 - Aeronautical Surveillance Manual
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional
import math
import random


# Speed of light in feet per nanosecond (approximately)
C_FT_PER_NS = 0.984252  # ~299,792,458 m/s converted


class MLATMode(Enum):
    """MLAT operating mode."""

    SURFACE = "surface"  # Airport surface (2D)
    TERMINAL = "terminal"  # Terminal area (3D)
    WIDE_AREA = "wide_area"  # En-route coverage (WAM)


class ReceiverStatus(Enum):
    """Receiver operational status."""

    OPERATIONAL = "operational"
    DEGRADED = "degraded"
    FAILED = "failed"
    MAINTENANCE = "maintenance"


@dataclass
class MLATReceiver:
    """Ground receiver station for MLAT system."""

    receiver_id: str
    name: str

    # Position
    latitude: float
    longitude: float
    elevation_ft: float

    # Timing
    clock_offset_ns: float = 0.0  # Clock offset from GPS time
    clock_drift_ns_per_sec: float = 0.0  # Clock drift rate

    # Status
    status: ReceiverStatus = ReceiverStatus.OPERATIONAL

    # Performance
    timing_accuracy_ns: float = 20.0  # Time measurement accuracy
    sensitivity_dbm: float = -90.0  # Receiver sensitivity

    # Statistics
    messages_received: int = 0
    last_reception: Optional[datetime] = None

    def receive_signal(
        self,
        target_lat: float,
        target_lon: float,
        target_alt_ft: float,
        signal_time: datetime,
    ) -> Optional[float]:
        """Simulate receiving a transponder signal.

        Args:
            target_lat: Target latitude
            target_lon: Target longitude
            target_alt_ft: Target altitude
            signal_time: Time of transmission

        Returns:
            Time of arrival in nanoseconds (from signal_time), or None if not received
        """
        if self.status != ReceiverStatus.OPERATIONAL:
            return None

        # Calculate slant range
        range_ft = self._calculate_range_ft(target_lat, target_lon, target_alt_ft)

        # Propagation delay
        prop_delay_ns = range_ft / C_FT_PER_NS

        # Add receiver timing errors
        timing_error = random.gauss(0, self.timing_accuracy_ns)

        # Add clock offset
        total_delay = prop_delay_ns + self.clock_offset_ns + timing_error

        self.messages_received += 1
        self.last_reception = signal_time

        return total_delay

    def _calculate_range_ft(
        self,
        lat: float,
        lon: float,
        alt_ft: float
    ) -> float:
        """Calculate slant range to target in feet."""
        # Horizontal distance
        dlat = lat - self.latitude
        dlon = lon - self.longitude

        # Feet per degree (approximate)
        ft_per_deg_lat = 364_000.0
        ft_per_deg_lon = 364_000.0 * math.cos(math.radians(self.latitude))

        dx = dlon * ft_per_deg_lon
        dy = dlat * ft_per_deg_lat
        dz = alt_ft - self.elevation_ft

        return math.sqrt(dx**2 + dy**2 + dz**2)


@dataclass
class MLATMeasurement:
    """Single MLAT measurement (TOA at one receiver)."""

    receiver_id: str
    timestamp: datetime
    toa_ns: float  # Time of arrival in nanoseconds
    signal_strength_dbm: float = 0.0


@dataclass
class TDOAPair:
    """Time Difference of Arrival between two receivers."""

    receiver1_id: str
    receiver2_id: str
    tdoa_ns: float  # TOA1 - TOA2


@dataclass
class MLATPosition:
    """Calculated MLAT position."""

    timestamp: datetime
    icao_address: str

    # Position
    latitude: float
    longitude: float
    altitude_ft: Optional[float] = None

    # Quality metrics
    gdop: float = 0.0  # Geometric Dilution of Precision
    receivers_used: int = 0
    position_accuracy_m: float = 0.0

    # Error estimates
    horizontal_error_m: float = 0.0
    vertical_error_m: float = 0.0

    # From transponder
    squawk: Optional[str] = None
    on_ground: bool = False


@dataclass
class MLATTrack:
    """MLAT track (correlated positions over time)."""

    track_id: str
    icao_address: str
    callsign: Optional[str] = None

    # Current state
    latitude: float = 0.0
    longitude: float = 0.0
    altitude_ft: float = 0.0
    ground_speed_kts: float = 0.0
    heading_deg: float = 0.0
    vertical_rate_fpm: float = 0.0

    # Quality
    track_quality: int = 0
    gdop: float = 0.0

    # Timing
    first_seen: Optional[datetime] = None
    last_seen: Optional[datetime] = None
    update_count: int = 0

    # Status
    on_ground: bool = False
    squawk: Optional[str] = None

    # History
    _position_history: list[tuple[datetime, float, float, float]] = field(
        default_factory=list
    )

    def update(self, position: MLATPosition) -> None:
        """Update track from new position.

        Args:
            position: New MLAT position
        """
        now = position.timestamp

        if self.first_seen is None:
            self.first_seen = now

        self.last_seen = now
        self.update_count += 1

        # Store history
        alt = position.altitude_ft or self.altitude_ft
        self._position_history.append(
            (now, position.latitude, position.longitude, alt)
        )
        if len(self._position_history) > 20:
            self._position_history.pop(0)

        # Update position
        self.latitude = position.latitude
        self.longitude = position.longitude
        if position.altitude_ft is not None:
            self.altitude_ft = position.altitude_ft

        self.on_ground = position.on_ground
        self.squawk = position.squawk or self.squawk
        self.gdop = position.gdop

        # Calculate velocity
        self._calculate_velocity()

    def _calculate_velocity(self) -> None:
        """Calculate velocity from position history."""
        if len(self._position_history) < 2:
            return

        t1, lat1, lon1, alt1 = self._position_history[-2]
        t2, lat2, lon2, alt2 = self._position_history[-1]

        dt = (t2 - t1).total_seconds()
        if dt <= 0:
            return

        dlat = lat2 - lat1
        dlon = lon2 - lon1

        nm_per_deg_lat = 60.0
        nm_per_deg_lon = 60.0 * math.cos(math.radians(lat1))

        dx = dlon * nm_per_deg_lon
        dy = dlat * nm_per_deg_lat
        distance_nm = math.sqrt(dx**2 + dy**2)

        self.ground_speed_kts = (distance_nm / dt) * 3600.0

        if distance_nm > 0.001:
            self.heading_deg = math.degrees(math.atan2(dx, dy)) % 360.0

        dalt = alt2 - alt1
        self.vertical_rate_fpm = (dalt / dt) * 60.0


@dataclass
class MLATSystemConfig:
    """Configuration for MLAT system."""

    system_id: str = "MLAT"
    mode: MLATMode = MLATMode.SURFACE

    # Geometry requirements
    min_receivers_2d: int = 3
    min_receivers_3d: int = 4

    # Position accuracy requirements
    max_gdop: float = 10.0  # Maximum acceptable GDOP
    target_accuracy_m: float = 25.0  # Target position accuracy

    # Timing
    update_rate_hz: float = 1.0

    # Track management
    track_initiation_count: int = 3
    track_coast_time_sec: float = 5.0
    track_drop_time_sec: float = 30.0


class MLATSystem:
    """Multilateration surveillance system.

    Processes transponder signals from multiple receivers
    to calculate aircraft positions using TDOA.
    """

    def __init__(self, config: MLATSystemConfig):
        """Initialize MLAT system.

        Args:
            config: System configuration
        """
        self.config = config
        self._receivers: dict[str, MLATReceiver] = {}
        self._tracks: dict[str, MLATTrack] = {}
        self._track_counter = 0

    def add_receiver(self, receiver: MLATReceiver) -> None:
        """Add a receiver to the system.

        Args:
            receiver: Receiver to add
        """
        self._receivers[receiver.receiver_id] = receiver

    def remove_receiver(self, receiver_id: str) -> bool:
        """Remove a receiver from the system.

        Args:
            receiver_id: Receiver ID

        Returns:
            True if removed
        """
        if receiver_id in self._receivers:
            del self._receivers[receiver_id]
            return True
        return False

    def get_receiver(self, receiver_id: str) -> Optional[MLATReceiver]:
        """Get receiver by ID.

        Args:
            receiver_id: Receiver ID

        Returns:
            Receiver if found
        """
        return self._receivers.get(receiver_id)

    def get_operational_receivers(self) -> list[MLATReceiver]:
        """Get all operational receivers.

        Returns:
            List of operational receivers
        """
        return [
            r for r in self._receivers.values()
            if r.status == ReceiverStatus.OPERATIONAL
        ]

    def process_target(
        self,
        icao_address: str,
        latitude: float,
        longitude: float,
        altitude_ft: float,
        squawk: Optional[str] = None,
        on_ground: bool = False,
        timestamp: Optional[datetime] = None,
    ) -> Optional[MLATPosition]:
        """Process a target through the MLAT system.

        Simulates signal reception at all receivers and calculates position.

        Args:
            icao_address: Target ICAO address
            latitude: True target latitude
            longitude: True target longitude
            altitude_ft: True target altitude
            squawk: Transponder squawk code
            on_ground: Whether target is on ground
            timestamp: Signal transmission time

        Returns:
            Calculated MLAT position or None if insufficient coverage
        """
        if timestamp is None:
            timestamp = datetime.now()

        # Collect TOA measurements from all receivers
        measurements: list[MLATMeasurement] = []

        for receiver in self.get_operational_receivers():
            toa = receiver.receive_signal(
                latitude, longitude, altitude_ft, timestamp
            )
            if toa is not None:
                measurements.append(MLATMeasurement(
                    receiver_id=receiver.receiver_id,
                    timestamp=timestamp,
                    toa_ns=toa,
                ))

        # Check minimum receivers
        min_required = (
            self.config.min_receivers_2d
            if on_ground
            else self.config.min_receivers_3d
        )

        if len(measurements) < min_required:
            return None

        # Calculate position (simplified - would use TDOA solver in practice)
        position = self._calculate_position(
            measurements, altitude_ft if on_ground else None, timestamp
        )

        if position is None:
            return None

        position.icao_address = icao_address
        position.squawk = squawk
        position.on_ground = on_ground
        position.receivers_used = len(measurements)

        # Add measurement noise (simulating MLAT accuracy)
        self._add_position_noise(position)

        # Update track
        self._update_track(icao_address, position)

        return position

    def _calculate_position(
        self,
        measurements: list[MLATMeasurement],
        known_altitude: Optional[float],
        timestamp: datetime,
    ) -> Optional[MLATPosition]:
        """Calculate position from TOA measurements.

        This is a simplified implementation. Real MLAT systems use
        iterative least-squares or other numerical methods.

        Args:
            measurements: TOA measurements
            known_altitude: Known altitude (for surface mode)
            timestamp: Measurement time

        Returns:
            Calculated position
        """
        # For simulation, use centroid of receivers as reference
        # and add errors based on geometry

        receivers_used = [
            self._receivers[m.receiver_id]
            for m in measurements
            if m.receiver_id in self._receivers
        ]

        if not receivers_used:
            return None

        # Calculate GDOP (simplified)
        gdop = self._calculate_gdop(receivers_used)

        if gdop > self.config.max_gdop:
            return None

        # Estimate position from receiver geometry
        # In reality, this would solve the TDOA equations
        lat_sum = sum(r.latitude for r in receivers_used)
        lon_sum = sum(r.longitude for r in receivers_used)
        n = len(receivers_used)

        # Centroid (as starting point - real system would iterate)
        est_lat = lat_sum / n
        est_lon = lon_sum / n

        # Use reference receiver TOA to estimate position
        ref = measurements[0]
        ref_receiver = self._receivers.get(ref.receiver_id)

        if ref_receiver:
            # Range from TOA
            range_ft = ref.toa_ns * C_FT_PER_NS

            # Apply small offset based on TDOA
            # (simplified - real solver would use all pairs)
            ft_per_deg = 364_000.0
            range_nm = range_ft / 6076.0

            # Adjust position towards reference receiver
            dlat = (ref_receiver.latitude - est_lat) * 0.1
            dlon = (ref_receiver.longitude - est_lon) * 0.1
            est_lat += dlat
            est_lon += dlon

        # Altitude estimation
        est_alt = known_altitude
        if est_alt is None and len(receivers_used) >= 4:
            # Estimate from TDOA (simplified)
            alt_sum = sum(r.elevation_ft for r in receivers_used)
            est_alt = (alt_sum / n) + 5000.0  # Crude estimate

        # Calculate accuracy based on GDOP
        accuracy_m = gdop * 10.0  # Base accuracy * GDOP

        return MLATPosition(
            timestamp=timestamp,
            icao_address="",  # Set by caller
            latitude=est_lat,
            longitude=est_lon,
            altitude_ft=est_alt,
            gdop=gdop,
            position_accuracy_m=accuracy_m,
            horizontal_error_m=accuracy_m,
            vertical_error_m=accuracy_m * 2 if est_alt else 0,
        )

    def _calculate_gdop(self, receivers: list[MLATReceiver]) -> float:
        """Calculate Geometric Dilution of Precision.

        GDOP indicates how receiver geometry affects position accuracy.
        Lower GDOP = better geometry = higher accuracy.

        Args:
            receivers: List of receivers

        Returns:
            GDOP value
        """
        if len(receivers) < 3:
            return float('inf')

        # Calculate centroid
        lat_sum = sum(r.latitude for r in receivers)
        lon_sum = sum(r.longitude for r in receivers)
        n = len(receivers)
        center_lat = lat_sum / n
        center_lon = lon_sum / n

        # Calculate spread (simplified GDOP proxy)
        spread = 0.0
        for r in receivers:
            dlat = r.latitude - center_lat
            dlon = r.longitude - center_lon
            spread += math.sqrt(dlat**2 + dlon**2)

        spread /= n

        # Convert to GDOP-like value (lower spread = higher GDOP)
        if spread < 0.001:
            return 100.0  # Very poor geometry

        gdop = 1.0 / (spread * 100)  # Scale factor
        return min(gdop, 20.0)  # Cap at 20

    def _add_position_noise(self, position: MLATPosition) -> None:
        """Add realistic position noise.

        Args:
            position: Position to modify
        """
        # Horizontal noise based on accuracy
        h_error_deg = position.horizontal_error_m / 111_000.0  # m to deg approx

        position.latitude += random.gauss(0, h_error_deg)
        position.longitude += random.gauss(0, h_error_deg)

        # Vertical noise
        if position.altitude_ft is not None:
            v_error_ft = position.vertical_error_m * 3.28084  # m to ft
            position.altitude_ft += random.gauss(0, v_error_ft)

    def _update_track(self, icao_address: str, position: MLATPosition) -> None:
        """Update track database.

        Args:
            icao_address: Target ICAO address
            position: New position
        """
        if icao_address not in self._tracks:
            self._track_counter += 1
            self._tracks[icao_address] = MLATTrack(
                track_id=f"M{self._track_counter:04d}",
                icao_address=icao_address,
            )

        self._tracks[icao_address].update(position)

    def get_track(self, icao_address: str) -> Optional[MLATTrack]:
        """Get track by ICAO address.

        Args:
            icao_address: ICAO address

        Returns:
            Track if found
        """
        return self._tracks.get(icao_address)

    def get_all_tracks(self) -> list[MLATTrack]:
        """Get all tracks.

        Returns:
            List of all tracks
        """
        return list(self._tracks.values())

    def get_statistics(self) -> dict:
        """Get system statistics.

        Returns:
            Dictionary with statistics
        """
        receivers = list(self._receivers.values())
        operational = [r for r in receivers if r.status == ReceiverStatus.OPERATIONAL]

        return {
            "system_id": self.config.system_id,
            "mode": self.config.mode.value,
            "total_receivers": len(receivers),
            "operational_receivers": len(operational),
            "total_tracks": len(self._tracks),
            "target_accuracy_m": self.config.target_accuracy_m,
        }


# Factory functions

def create_mlat_receiver(
    receiver_id: str,
    name: str,
    latitude: float,
    longitude: float,
    elevation_ft: float = 0.0,
    timing_accuracy_ns: float = 20.0,
) -> MLATReceiver:
    """Create an MLAT receiver.

    Args:
        receiver_id: Receiver identifier
        name: Receiver name
        latitude: Receiver latitude
        longitude: Receiver longitude
        elevation_ft: Receiver elevation
        timing_accuracy_ns: Timing accuracy in nanoseconds

    Returns:
        Configured MLAT receiver
    """
    return MLATReceiver(
        receiver_id=receiver_id,
        name=name,
        latitude=latitude,
        longitude=longitude,
        elevation_ft=elevation_ft,
        timing_accuracy_ns=timing_accuracy_ns,
    )


def create_surface_mlat_system(
    system_id: str = "MLAT_SURFACE",
    target_accuracy_m: float = 7.5,
) -> MLATSystem:
    """Create a surface MLAT system.

    Args:
        system_id: System identifier
        target_accuracy_m: Target accuracy in meters

    Returns:
        Configured MLAT system
    """
    config = MLATSystemConfig(
        system_id=system_id,
        mode=MLATMode.SURFACE,
        min_receivers_2d=3,
        min_receivers_3d=4,
        target_accuracy_m=target_accuracy_m,
        update_rate_hz=2.0,
    )
    return MLATSystem(config)


def create_wide_area_mlat_system(
    system_id: str = "WAM",
    target_accuracy_m: float = 50.0,
) -> MLATSystem:
    """Create a wide area multilateration system.

    Args:
        system_id: System identifier
        target_accuracy_m: Target accuracy in meters

    Returns:
        Configured WAM system
    """
    config = MLATSystemConfig(
        system_id=system_id,
        mode=MLATMode.WIDE_AREA,
        min_receivers_2d=3,
        min_receivers_3d=4,
        target_accuracy_m=target_accuracy_m,
        max_gdop=15.0,
        update_rate_hz=1.0,
    )
    return MLATSystem(config)


def create_airport_mlat_network(
    airport_icao: str,
    center_lat: float,
    center_lon: float,
    elevation_ft: float = 0.0,
    radius_nm: float = 2.0,
    num_receivers: int = 6,
) -> tuple[MLATSystem, list[MLATReceiver]]:
    """Create an airport MLAT network with receivers.

    Args:
        airport_icao: Airport ICAO code
        center_lat: Airport center latitude
        center_lon: Airport center longitude
        elevation_ft: Airport elevation
        radius_nm: Receiver placement radius
        num_receivers: Number of receivers

    Returns:
        Tuple of (MLAT system, list of receivers)
    """
    system = create_surface_mlat_system(f"MLAT_{airport_icao}")
    receivers: list[MLATReceiver] = []

    # Place receivers around the airport
    for i in range(num_receivers):
        angle = (360.0 / num_receivers) * i
        angle_rad = math.radians(angle)

        # Position offset (approximate)
        dlat = (radius_nm / 60.0) * math.cos(angle_rad)
        dlon = (radius_nm / 60.0) * math.sin(angle_rad) / math.cos(math.radians(center_lat))

        receiver = create_mlat_receiver(
            receiver_id=f"{airport_icao}_RU{i+1:02d}",
            name=f"{airport_icao} RU{i+1}",
            latitude=center_lat + dlat,
            longitude=center_lon + dlon,
            elevation_ft=elevation_ft,
        )

        system.add_receiver(receiver)
        receivers.append(receiver)

    return system, receivers
