"""ADS-B (Automatic Dependent Surveillance-Broadcast) simulation.

Implements ADS-B Out and ADS-B In per DO-260B and 14 CFR 91.225/91.227.

ADS-B Out Requirements (14 CFR 91.225):
- Class A airspace
- Class B and C airspace
- Class E airspace at/above 10,000 ft MSL (excluding below 2,500 ft AGL)
- Within 30 nm of Class B primary airports
- Above Class C airspace up to 10,000 ft MSL
- Class E airspace over Gulf of Mexico at/above 3,000 ft MSL

Message Types:
- Airborne Position (DF17, TC 9-18)
- Surface Position (DF17, TC 5-8)
- Airborne Velocity (DF17, TC 19)
- Aircraft Identification (DF17, TC 1-4)
- Aircraft Status (DF17, TC 28)
- Target State and Status (DF17, TC 29)

References:
    - DO-260B: MOPS for 1090ES ADS-B
    - DO-282B: MOPS for UAT ADS-B
    - 14 CFR 91.225, 91.227: ADS-B Out requirements
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, IntEnum
from typing import Optional
import math


class ADSBMessageType(Enum):
    """ADS-B message types per DO-260B."""

    IDENTIFICATION = "identification"  # TC 1-4: Aircraft ID and category
    SURFACE_POSITION = "surface_position"  # TC 5-8: Surface position
    AIRBORNE_POSITION_BARO = "airborne_position_baro"  # TC 9-18: Airborne pos (baro alt)
    AIRBORNE_POSITION_GNSS = "airborne_position_gnss"  # TC 20-22: Airborne pos (GNSS alt)
    AIRBORNE_VELOCITY = "airborne_velocity"  # TC 19: Ground speed/heading or airspeed
    AIRCRAFT_STATUS = "aircraft_status"  # TC 28: Emergency/priority status
    TARGET_STATE = "target_state"  # TC 29: Selected altitude, heading


class EmitterCategory(IntEnum):
    """Aircraft emitter category per DO-260B Table 2-9."""

    NO_INFO = 0
    LIGHT = 1  # < 15,500 lbs
    SMALL = 2  # 15,500 - 75,000 lbs
    LARGE = 3  # 75,000 - 300,000 lbs
    HIGH_VORTEX_LARGE = 4  # B757
    HEAVY = 5  # > 300,000 lbs
    HIGH_PERFORMANCE = 6  # > 5G and > 400 kts
    ROTORCRAFT = 7
    GLIDER = 9
    LIGHTER_THAN_AIR = 10
    PARACHUTIST = 11
    ULTRALIGHT = 12
    UAV = 14
    SPACE_VEHICLE = 15
    SURFACE_EMERGENCY = 17
    SURFACE_SERVICE = 18
    GROUND_OBSTRUCTION = 19


class SIL(IntEnum):
    """Source Integrity Level - probability of exceeding containment radius.

    Per DO-260B Table 2-73.
    """

    UNKNOWN = 0  # Unknown
    LEVEL_1 = 1  # < 1e-3 per flight hour
    LEVEL_2 = 2  # < 1e-5 per flight hour
    LEVEL_3 = 3  # < 1e-7 per flight hour


class SDA(IntEnum):
    """System Design Assurance - design assurance level.

    Per DO-260B Table 2-73.
    """

    UNKNOWN = 0
    LEVEL_1 = 1  # Probability of undetected failure < 1e-3/hr
    LEVEL_2 = 2  # Probability of undetected failure < 1e-5/hr
    LEVEL_3 = 3  # Probability of undetected failure < 1e-7/hr


class NIC(IntEnum):
    """Navigation Integrity Category - containment radius.

    Per DO-260B Table 2-69.
    """

    UNKNOWN = 0  # Rc unknown
    NIC_1 = 1  # Rc < 37.04 km (20 nm)
    NIC_2 = 2  # Rc < 14.816 km (8 nm)
    NIC_3 = 3  # Rc < 7.408 km (4 nm)
    NIC_4 = 4  # Rc < 3.704 km (2 nm)
    NIC_5 = 5  # Rc < 1852 m (1 nm)
    NIC_6 = 6  # Rc < 1111.2 m (0.6 nm)
    NIC_7 = 7  # Rc < 370.4 m (0.2 nm)
    NIC_8 = 8  # Rc < 185.2 m (0.1 nm)
    NIC_9 = 9  # Rc < 75 m
    NIC_10 = 10  # Rc < 25 m
    NIC_11 = 11  # Rc < 7.5 m


class NAC(IntEnum):
    """Navigation Accuracy Category for Position.

    Per DO-260B Table 2-71.
    """

    UNKNOWN = 0  # EPU >= 18.52 km (10 nm)
    NAC_1 = 1  # EPU < 18.52 km (10 nm)
    NAC_2 = 2  # EPU < 7.408 km (4 nm)
    NAC_3 = 3  # EPU < 3.704 km (2 nm)
    NAC_4 = 4  # EPU < 1852 m (1 nm)
    NAC_5 = 5  # EPU < 926 m (0.5 nm)
    NAC_6 = 6  # EPU < 555.6 m (0.3 nm)
    NAC_7 = 7  # EPU < 185.2 m (0.1 nm)
    NAC_8 = 8  # EPU < 92.6 m (0.05 nm)
    NAC_9 = 9  # EPU < 30 m
    NAC_10 = 10  # EPU < 10 m
    NAC_11 = 11  # EPU < 3 m


class NACv(IntEnum):
    """Navigation Accuracy Category for Velocity.

    Per DO-260B Table 2-72.
    """

    UNKNOWN = 0  # Unknown or >= 10 m/s
    NAC_1 = 1  # < 10 m/s
    NAC_2 = 2  # < 3 m/s
    NAC_3 = 3  # < 1 m/s
    NAC_4 = 4  # < 0.3 m/s


class SurfaceMovementQuality(IntEnum):
    """Surface position quality indicators."""

    UNKNOWN = 0
    TAXIING = 1
    STOPPED = 2
    MOVING = 3


class EmergencyState(Enum):
    """Aircraft emergency/priority status per DO-260B."""

    NO_EMERGENCY = "none"
    GENERAL_EMERGENCY = "general"  # 7700
    LIFEGUARD_MEDICAL = "medical"
    MINIMUM_FUEL = "min_fuel"
    NO_COMMUNICATIONS = "nordo"  # 7600
    UNLAWFUL_INTERFERENCE = "hijack"  # 7500
    DOWNED_AIRCRAFT = "downed"


@dataclass
class ADSBMessage:
    """ADS-B message content.

    Represents a single ADS-B broadcast message with all
    relevant surveillance data.
    """

    # Message metadata
    message_type: ADSBMessageType
    timestamp: datetime
    icao_address: str  # 24-bit ICAO address (hex)

    # Identification (TC 1-4)
    callsign: str = ""
    emitter_category: EmitterCategory = EmitterCategory.NO_INFO

    # Position (TC 5-18, 20-22)
    latitude: float = 0.0
    longitude: float = 0.0
    altitude_ft: float = 0.0
    altitude_source: str = "baro"  # "baro" or "gnss"
    on_ground: bool = False

    # Velocity (TC 19)
    ground_speed_kts: float = 0.0
    track_angle_deg: float = 0.0  # True track
    vertical_rate_fpm: float = 0.0
    vertical_rate_source: str = "baro"  # "baro" or "gnss"

    # Integrity/Accuracy
    nic: NIC = NIC.UNKNOWN
    nac_p: NAC = NAC.UNKNOWN
    nac_v: NACv = NACv.UNKNOWN
    sil: SIL = SIL.UNKNOWN
    sda: SDA = SDA.UNKNOWN

    # Status
    emergency_state: EmergencyState = EmergencyState.NO_EMERGENCY
    spi: bool = False  # Special Position Indicator (IDENT)

    # Target state (TC 29)
    selected_altitude_ft: Optional[float] = None
    selected_heading_deg: Optional[float] = None
    barometric_setting: Optional[float] = None  # inHg

    # Surface movement
    surface_ground_speed_kts: float = 0.0
    surface_track_valid: bool = False

    def to_dict(self) -> dict:
        """Convert message to dictionary format."""
        return {
            "type": self.message_type.value,
            "timestamp": self.timestamp.isoformat(),
            "icao": self.icao_address,
            "callsign": self.callsign,
            "category": self.emitter_category.value,
            "lat": self.latitude,
            "lon": self.longitude,
            "alt": self.altitude_ft,
            "alt_source": self.altitude_source,
            "on_ground": self.on_ground,
            "gs": self.ground_speed_kts,
            "track": self.track_angle_deg,
            "vs": self.vertical_rate_fpm,
            "nic": self.nic.value,
            "nac_p": self.nac_p.value,
            "sil": self.sil.value,
            "emergency": self.emergency_state.value,
        }


@dataclass
class ADSBTransponderConfig:
    """Configuration for ADS-B transponder."""

    # Equipment class
    version: int = 2  # DO-260B version (0, 1, or 2)
    uat_capable: bool = False  # UAT (978 MHz) in addition to 1090ES

    # Position source
    position_source: str = "gnss"  # "gnss" or "iru"
    gnss_antenna_offset_m: float = 0.0

    # Altitude source
    baro_altitude: bool = True
    gnss_altitude: bool = True

    # Capabilities
    tcas_operational: bool = True
    ident_capable: bool = True
    target_state_capable: bool = True  # TC 29

    # Transmit rates (seconds)
    position_rate_airborne: float = 0.5  # 2 Hz
    position_rate_surface: float = 0.5  # 2 Hz
    velocity_rate: float = 0.5  # 2 Hz
    identification_rate: float = 5.0  # Every 5 seconds

    # Integrity levels (typical for modern equipment)
    default_nic: NIC = NIC.NIC_8
    default_nac_p: NAC = NAC.NAC_8
    default_sil: SIL = SIL.LEVEL_3
    default_sda: SDA = SDA.LEVEL_2


@dataclass
class ADSBTransponder:
    """ADS-B Out transponder simulation.

    Simulates 1090ES ADS-B transponder per DO-260B, generating
    position, velocity, and identification broadcasts.
    """

    icao_address: str
    callsign: str
    config: ADSBTransponderConfig = field(default_factory=ADSBTransponderConfig)

    # Current state
    _latitude: float = 0.0
    _longitude: float = 0.0
    _altitude_ft: float = 0.0
    _ground_speed_kts: float = 0.0
    _track_deg: float = 0.0
    _vertical_rate_fpm: float = 0.0
    _on_ground: bool = True
    _squawk: str = "1200"
    _ident_active: bool = False

    # Selected values
    _selected_altitude_ft: Optional[float] = None
    _selected_heading_deg: Optional[float] = None
    _baro_setting_inhg: float = 29.92

    # Message timing
    _last_position_time: Optional[datetime] = None
    _last_velocity_time: Optional[datetime] = None
    _last_ident_time: Optional[datetime] = None

    # Emitter info
    _emitter_category: EmitterCategory = EmitterCategory.NO_INFO
    _emergency_state: EmergencyState = EmergencyState.NO_EMERGENCY

    def update_position(
        self,
        latitude: float,
        longitude: float,
        altitude_ft: float,
        on_ground: bool = False
    ) -> None:
        """Update transponder position.

        Args:
            latitude: Current latitude
            longitude: Current longitude
            altitude_ft: Current altitude in feet
            on_ground: Whether aircraft is on ground
        """
        self._latitude = latitude
        self._longitude = longitude
        self._altitude_ft = altitude_ft
        self._on_ground = on_ground

    def update_velocity(
        self,
        ground_speed_kts: float,
        track_deg: float,
        vertical_rate_fpm: float = 0.0
    ) -> None:
        """Update transponder velocity.

        Args:
            ground_speed_kts: Ground speed in knots
            track_deg: True track in degrees
            vertical_rate_fpm: Vertical rate in feet per minute
        """
        self._ground_speed_kts = ground_speed_kts
        self._track_deg = track_deg
        self._vertical_rate_fpm = vertical_rate_fpm

    def set_squawk(self, squawk: str) -> None:
        """Set transponder squawk code.

        Args:
            squawk: 4-digit octal squawk code
        """
        self._squawk = squawk

        # Auto-detect emergency codes
        if squawk == "7700":
            self._emergency_state = EmergencyState.GENERAL_EMERGENCY
        elif squawk == "7600":
            self._emergency_state = EmergencyState.NO_COMMUNICATIONS
        elif squawk == "7500":
            self._emergency_state = EmergencyState.UNLAWFUL_INTERFERENCE
        else:
            self._emergency_state = EmergencyState.NO_EMERGENCY

    def set_selected_altitude(self, altitude_ft: float) -> None:
        """Set selected altitude from FMS/autopilot.

        Args:
            altitude_ft: Selected altitude in feet
        """
        self._selected_altitude_ft = altitude_ft

    def set_selected_heading(self, heading_deg: float) -> None:
        """Set selected heading from FMS/autopilot.

        Args:
            heading_deg: Selected heading in degrees
        """
        self._selected_heading_deg = heading_deg

    def set_baro_setting(self, inhg: float) -> None:
        """Set altimeter setting.

        Args:
            inhg: Barometric setting in inches of mercury
        """
        self._baro_setting_inhg = inhg

    def set_emitter_category(self, category: EmitterCategory) -> None:
        """Set aircraft emitter category.

        Args:
            category: Emitter category
        """
        self._emitter_category = category

    def activate_ident(self) -> None:
        """Activate IDENT (SPI) for 18 seconds."""
        self._ident_active = True

    def deactivate_ident(self) -> None:
        """Deactivate IDENT."""
        self._ident_active = False

    def generate_messages(self, now: Optional[datetime] = None) -> list[ADSBMessage]:
        """Generate ADS-B messages based on timing.

        Args:
            now: Current time (default: now)

        Returns:
            List of messages to broadcast
        """
        if now is None:
            now = datetime.now()

        messages: list[ADSBMessage] = []

        # Position message
        if self._should_send_position(now):
            messages.append(self._create_position_message(now))
            self._last_position_time = now

        # Velocity message
        if self._should_send_velocity(now):
            messages.append(self._create_velocity_message(now))
            self._last_velocity_time = now

        # Identification message
        if self._should_send_identification(now):
            messages.append(self._create_identification_message(now))
            self._last_ident_time = now

        # Target state (if capable and selected values set)
        if self.config.target_state_capable and self._selected_altitude_ft is not None:
            messages.append(self._create_target_state_message(now))

        return messages

    def _should_send_position(self, now: datetime) -> bool:
        """Check if position message should be sent."""
        if self._last_position_time is None:
            return True

        rate = (
            self.config.position_rate_surface
            if self._on_ground
            else self.config.position_rate_airborne
        )
        elapsed = (now - self._last_position_time).total_seconds()
        return elapsed >= rate

    def _should_send_velocity(self, now: datetime) -> bool:
        """Check if velocity message should be sent."""
        if self._on_ground:
            return False  # No airborne velocity on ground

        if self._last_velocity_time is None:
            return True

        elapsed = (now - self._last_velocity_time).total_seconds()
        return elapsed >= self.config.velocity_rate

    def _should_send_identification(self, now: datetime) -> bool:
        """Check if identification message should be sent."""
        if self._last_ident_time is None:
            return True

        elapsed = (now - self._last_ident_time).total_seconds()
        return elapsed >= self.config.identification_rate

    def _create_position_message(self, now: datetime) -> ADSBMessage:
        """Create position message."""
        msg_type = (
            ADSBMessageType.SURFACE_POSITION
            if self._on_ground
            else ADSBMessageType.AIRBORNE_POSITION_BARO
        )

        return ADSBMessage(
            message_type=msg_type,
            timestamp=now,
            icao_address=self.icao_address,
            callsign=self.callsign,
            emitter_category=self._emitter_category,
            latitude=self._latitude,
            longitude=self._longitude,
            altitude_ft=self._altitude_ft,
            altitude_source="baro",
            on_ground=self._on_ground,
            ground_speed_kts=self._ground_speed_kts if self._on_ground else 0.0,
            track_angle_deg=self._track_deg,
            nic=self.config.default_nic,
            nac_p=self.config.default_nac_p,
            sil=self.config.default_sil,
            sda=self.config.default_sda,
            emergency_state=self._emergency_state,
            spi=self._ident_active,
            surface_ground_speed_kts=self._ground_speed_kts if self._on_ground else 0.0,
            surface_track_valid=self._on_ground and self._ground_speed_kts > 2.0,
        )

    def _create_velocity_message(self, now: datetime) -> ADSBMessage:
        """Create velocity message."""
        return ADSBMessage(
            message_type=ADSBMessageType.AIRBORNE_VELOCITY,
            timestamp=now,
            icao_address=self.icao_address,
            callsign=self.callsign,
            ground_speed_kts=self._ground_speed_kts,
            track_angle_deg=self._track_deg,
            vertical_rate_fpm=self._vertical_rate_fpm,
            vertical_rate_source="baro",
            nac_v=NACv.NAC_2,  # Typical GPS-derived velocity accuracy
        )

    def _create_identification_message(self, now: datetime) -> ADSBMessage:
        """Create identification message."""
        return ADSBMessage(
            message_type=ADSBMessageType.IDENTIFICATION,
            timestamp=now,
            icao_address=self.icao_address,
            callsign=self.callsign,
            emitter_category=self._emitter_category,
            emergency_state=self._emergency_state,
            spi=self._ident_active,
        )

    def _create_target_state_message(self, now: datetime) -> ADSBMessage:
        """Create target state message."""
        return ADSBMessage(
            message_type=ADSBMessageType.TARGET_STATE,
            timestamp=now,
            icao_address=self.icao_address,
            callsign=self.callsign,
            selected_altitude_ft=self._selected_altitude_ft,
            selected_heading_deg=self._selected_heading_deg,
            barometric_setting=self._baro_setting_inhg,
        )

    def get_status(self) -> dict:
        """Get transponder status summary.

        Returns:
            Dictionary with status information
        """
        return {
            "icao": self.icao_address,
            "callsign": self.callsign,
            "squawk": self._squawk,
            "position": (self._latitude, self._longitude, self._altitude_ft),
            "velocity": (self._ground_speed_kts, self._track_deg),
            "on_ground": self._on_ground,
            "emergency": self._emergency_state.value,
            "ident_active": self._ident_active,
            "category": self._emitter_category.value,
        }


@dataclass
class ADSBTarget:
    """Tracked ADS-B target from receiver."""

    icao_address: str
    callsign: str
    emitter_category: EmitterCategory

    # Position
    latitude: float
    longitude: float
    altitude_ft: float
    on_ground: bool

    # Velocity
    ground_speed_kts: float
    track_deg: float
    vertical_rate_fpm: float

    # Quality
    nic: NIC
    nac_p: NAC
    sil: SIL

    # Timing
    last_position_time: datetime
    last_velocity_time: datetime
    messages_received: int

    # Status
    emergency_state: EmergencyState
    spi: bool

    # Calculated fields
    distance_nm: float = 0.0
    bearing_deg: float = 0.0
    relative_altitude_ft: float = 0.0

    @property
    def age_seconds(self) -> float:
        """Time since last update."""
        return (datetime.now() - self.last_position_time).total_seconds()

    @property
    def is_stale(self) -> bool:
        """Check if target data is stale (> 60 seconds)."""
        return self.age_seconds > 60.0


@dataclass
class ADSBReceiverConfig:
    """Configuration for ADS-B receiver."""

    # Receiver position
    latitude: float = 0.0
    longitude: float = 0.0
    altitude_ft: float = 0.0

    # Range limits
    max_range_nm: float = 250.0  # Typical ground station range
    min_altitude_ft: float = 0.0

    # Filtering
    filter_surface: bool = False  # Filter out surface targets
    filter_military: bool = False  # Filter military ICAO addresses

    # Stale target timeout
    target_timeout_sec: float = 60.0

    # TIS-B capability (ground station rebroadcast)
    tisb_capable: bool = False


class ADSBReceiver:
    """ADS-B In receiver simulation.

    Receives and tracks ADS-B targets, maintaining a picture
    of nearby traffic.
    """

    def __init__(self, config: Optional[ADSBReceiverConfig] = None):
        """Initialize ADS-B receiver.

        Args:
            config: Receiver configuration
        """
        self.config = config or ADSBReceiverConfig()
        self._targets: dict[str, ADSBTarget] = {}
        self._message_count: int = 0
        self._own_icao: Optional[str] = None

    def set_position(self, lat: float, lon: float, alt_ft: float) -> None:
        """Update receiver position.

        Args:
            lat: Latitude
            lon: Longitude
            alt_ft: Altitude in feet
        """
        self.config.latitude = lat
        self.config.longitude = lon
        self.config.altitude_ft = alt_ft

    def set_own_aircraft(self, icao: str) -> None:
        """Set own aircraft ICAO to filter from traffic.

        Args:
            icao: Own aircraft ICAO address
        """
        self._own_icao = icao

    def process_message(self, message: ADSBMessage) -> Optional[ADSBTarget]:
        """Process received ADS-B message.

        Args:
            message: ADS-B message

        Returns:
            Updated target or None if filtered
        """
        self._message_count += 1

        # Filter own aircraft
        if message.icao_address == self._own_icao:
            return None

        # Check range
        distance = self._calculate_distance(
            message.latitude, message.longitude
        )
        if distance > self.config.max_range_nm:
            return None

        # Filter surface if configured
        if self.config.filter_surface and message.on_ground:
            return None

        # Get or create target
        target = self._targets.get(message.icao_address)

        if target is None:
            # New target
            target = ADSBTarget(
                icao_address=message.icao_address,
                callsign=message.callsign or "UNKNOWN",
                emitter_category=message.emitter_category,
                latitude=message.latitude,
                longitude=message.longitude,
                altitude_ft=message.altitude_ft,
                on_ground=message.on_ground,
                ground_speed_kts=message.ground_speed_kts,
                track_deg=message.track_angle_deg,
                vertical_rate_fpm=message.vertical_rate_fpm,
                nic=message.nic,
                nac_p=message.nac_p,
                sil=message.sil,
                last_position_time=message.timestamp,
                last_velocity_time=message.timestamp,
                messages_received=1,
                emergency_state=message.emergency_state,
                spi=message.spi,
            )
            self._targets[message.icao_address] = target
        else:
            # Update existing target
            self._update_target(target, message)

        # Calculate relative position
        target.distance_nm = distance
        target.bearing_deg = self._calculate_bearing(
            target.latitude, target.longitude
        )
        target.relative_altitude_ft = target.altitude_ft - self.config.altitude_ft

        return target

    def _update_target(self, target: ADSBTarget, message: ADSBMessage) -> None:
        """Update target from message."""
        target.messages_received += 1

        if message.callsign:
            target.callsign = message.callsign

        if message.emitter_category != EmitterCategory.NO_INFO:
            target.emitter_category = message.emitter_category

        # Update position
        if message.message_type in (
            ADSBMessageType.SURFACE_POSITION,
            ADSBMessageType.AIRBORNE_POSITION_BARO,
            ADSBMessageType.AIRBORNE_POSITION_GNSS,
        ):
            target.latitude = message.latitude
            target.longitude = message.longitude
            target.altitude_ft = message.altitude_ft
            target.on_ground = message.on_ground
            target.nic = message.nic
            target.nac_p = message.nac_p
            target.sil = message.sil
            target.last_position_time = message.timestamp

        # Update velocity
        if message.message_type == ADSBMessageType.AIRBORNE_VELOCITY:
            target.ground_speed_kts = message.ground_speed_kts
            target.track_deg = message.track_angle_deg
            target.vertical_rate_fpm = message.vertical_rate_fpm
            target.last_velocity_time = message.timestamp

        # Update status
        target.emergency_state = message.emergency_state
        target.spi = message.spi

    def get_target(self, icao: str) -> Optional[ADSBTarget]:
        """Get target by ICAO address.

        Args:
            icao: ICAO address

        Returns:
            Target if found
        """
        return self._targets.get(icao)

    def get_all_targets(self) -> list[ADSBTarget]:
        """Get all tracked targets.

        Returns:
            List of all targets
        """
        return list(self._targets.values())

    def get_traffic_in_range(
        self,
        range_nm: float,
        min_alt_ft: Optional[float] = None,
        max_alt_ft: Optional[float] = None
    ) -> list[ADSBTarget]:
        """Get traffic within specified range and altitude.

        Args:
            range_nm: Range in nautical miles
            min_alt_ft: Minimum altitude filter
            max_alt_ft: Maximum altitude filter

        Returns:
            List of targets in range
        """
        result: list[ADSBTarget] = []

        for target in self._targets.values():
            if target.is_stale:
                continue

            if target.distance_nm > range_nm:
                continue

            if min_alt_ft is not None and target.altitude_ft < min_alt_ft:
                continue

            if max_alt_ft is not None and target.altitude_ft > max_alt_ft:
                continue

            result.append(target)

        # Sort by distance
        result.sort(key=lambda t: t.distance_nm)
        return result

    def get_closest_traffic(self) -> Optional[ADSBTarget]:
        """Get closest traffic target.

        Returns:
            Closest non-stale target
        """
        closest: Optional[ADSBTarget] = None
        min_dist = float('inf')

        for target in self._targets.values():
            if target.is_stale:
                continue

            if target.distance_nm < min_dist:
                min_dist = target.distance_nm
                closest = target

        return closest

    def get_emergency_traffic(self) -> list[ADSBTarget]:
        """Get all targets declaring emergency.

        Returns:
            List of emergency targets
        """
        return [
            t for t in self._targets.values()
            if t.emergency_state != EmergencyState.NO_EMERGENCY
            and not t.is_stale
        ]

    def purge_stale_targets(self) -> int:
        """Remove stale targets.

        Returns:
            Number of targets removed
        """
        stale = [
            icao for icao, target in self._targets.items()
            if target.age_seconds > self.config.target_timeout_sec
        ]

        for icao in stale:
            del self._targets[icao]

        return len(stale)

    def get_statistics(self) -> dict:
        """Get receiver statistics.

        Returns:
            Dictionary with statistics
        """
        targets = list(self._targets.values())
        active = [t for t in targets if not t.is_stale]

        return {
            "total_messages": self._message_count,
            "total_targets": len(targets),
            "active_targets": len(active),
            "stale_targets": len(targets) - len(active),
            "emergency_targets": len(self.get_emergency_traffic()),
            "surface_targets": len([t for t in active if t.on_ground]),
            "airborne_targets": len([t for t in active if not t.on_ground]),
        }

    def _calculate_distance(self, lat: float, lon: float) -> float:
        """Calculate distance to target in nautical miles."""
        if self.config.latitude == 0 and self.config.longitude == 0:
            return 0.0

        # Haversine formula
        lat1 = math.radians(self.config.latitude)
        lat2 = math.radians(lat)
        dlat = math.radians(lat - self.config.latitude)
        dlon = math.radians(lon - self.config.longitude)

        a = (
            math.sin(dlat / 2) ** 2 +
            math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
        )
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

        # Earth radius in nm
        r_nm = 3440.065
        return r_nm * c

    def _calculate_bearing(self, lat: float, lon: float) -> float:
        """Calculate bearing to target in degrees."""
        if self.config.latitude == 0 and self.config.longitude == 0:
            return 0.0

        lat1 = math.radians(self.config.latitude)
        lat2 = math.radians(lat)
        dlon = math.radians(lon - self.config.longitude)

        x = math.sin(dlon) * math.cos(lat2)
        y = (
            math.cos(lat1) * math.sin(lat2) -
            math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
        )

        bearing = math.degrees(math.atan2(x, y))
        return (bearing + 360) % 360


# Factory functions

def create_adsb_transponder(
    icao_address: str,
    callsign: str,
    emitter_category: EmitterCategory = EmitterCategory.LARGE,
) -> ADSBTransponder:
    """Create an ADS-B transponder.

    Args:
        icao_address: 24-bit ICAO address (hex string)
        callsign: Aircraft callsign
        emitter_category: Aircraft category

    Returns:
        Configured ADS-B transponder
    """
    xpdr = ADSBTransponder(
        icao_address=icao_address,
        callsign=callsign,
    )
    xpdr.set_emitter_category(emitter_category)
    return xpdr


def create_adsb_receiver(
    latitude: float = 0.0,
    longitude: float = 0.0,
    altitude_ft: float = 0.0,
    max_range_nm: float = 250.0,
) -> ADSBReceiver:
    """Create an ADS-B receiver.

    Args:
        latitude: Receiver latitude
        longitude: Receiver longitude
        altitude_ft: Receiver altitude
        max_range_nm: Maximum reception range

    Returns:
        Configured ADS-B receiver
    """
    config = ADSBReceiverConfig(
        latitude=latitude,
        longitude=longitude,
        altitude_ft=altitude_ft,
        max_range_nm=max_range_nm,
    )
    return ADSBReceiver(config)


def icao_to_category(aircraft_type: str) -> EmitterCategory:
    """Map aircraft type to emitter category.

    Args:
        aircraft_type: ICAO aircraft type code

    Returns:
        Emitter category
    """
    # Heavy aircraft
    heavy_types = {"A388", "A380", "B744", "B748", "B77W", "B77L", "A346", "A343"}
    if aircraft_type in heavy_types:
        return EmitterCategory.HEAVY

    # B757 - special wake category
    if aircraft_type in {"B752", "B753"}:
        return EmitterCategory.HIGH_VORTEX_LARGE

    # Large aircraft
    large_types = {
        "A321", "A320", "A319", "A318",
        "B738", "B739", "B737", "B38M", "B39M",
        "B763", "B764", "B772", "B773",
        "A333", "A332", "A339", "A359",
        "MD11", "MD80", "MD82", "MD83",
    }
    if aircraft_type in large_types:
        return EmitterCategory.LARGE

    # Small jets
    small_types = {
        "E170", "E175", "E190", "E195",
        "CRJ2", "CRJ7", "CRJ9",
        "C56X", "C550", "C560",
        "LJ35", "LJ45", "LJ60",
    }
    if aircraft_type in small_types:
        return EmitterCategory.SMALL

    # Light aircraft
    light_types = {"C172", "C182", "C206", "PA28", "PA32", "BE36", "SR22"}
    if aircraft_type in light_types:
        return EmitterCategory.LIGHT

    # Rotorcraft
    rotor_types = {"B412", "S76", "EC35", "EC45", "R44", "R22"}
    if aircraft_type in rotor_types:
        return EmitterCategory.ROTORCRAFT

    # Default to small
    return EmitterCategory.SMALL
