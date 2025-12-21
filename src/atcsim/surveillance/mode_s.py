"""Mode S transponder and Enhanced Surveillance simulation.

Mode S (Select) is a secondary surveillance radar system that enables
selective interrogation of aircraft transponders, providing higher
data integrity and supporting Enhanced Surveillance (EHS) data.

Mode S Formats:
- DF0: Short air-air surveillance (ACAS)
- DF4: Surveillance, altitude reply
- DF5: Surveillance, identity reply
- DF11: All-call reply (acquisition squitter)
- DF16: Long air-air surveillance (ACAS)
- DF17: Extended squitter (ADS-B)
- DF20: Comm-B, altitude reply
- DF21: Comm-B, identity reply

Enhanced Surveillance (EHS) BDS Codes:
- BDS 4,0: Selected vertical intention
- BDS 5,0: Track and turn report
- BDS 6,0: Heading and speed report

References:
    - ICAO Annex 10, Vol IV - Surveillance Radar
    - EUROCAE ED-73E - Mode S MOPS
    - EUROCAE ED-116 - Mode S EHS
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, IntEnum
from typing import Optional
import math


class TransponderMode(Enum):
    """Transponder operating modes."""

    OFF = "off"
    STANDBY = "standby"
    ON = "on"  # Mode A/C only
    ALT = "alt"  # Mode A/C + altitude
    TA_ONLY = "ta_only"  # TCAS TA only
    TA_RA = "ta_ra"  # TCAS TA/RA


class ModeSFormat(IntEnum):
    """Mode S downlink format codes."""

    DF0_SHORT_ACAS = 0
    DF4_ALTITUDE = 4
    DF5_IDENTITY = 5
    DF11_ALL_CALL = 11
    DF16_LONG_ACAS = 16
    DF17_EXTENDED_SQUITTER = 17
    DF18_TIS_B = 18
    DF20_COMM_B_ALT = 20
    DF21_COMM_B_ID = 21


class BDSCode(Enum):
    """Comm-B Data Selector (BDS) codes for EHS."""

    BDS_10 = "1,0"  # Data link capability
    BDS_17 = "1,7"  # Common usage GICB capability
    BDS_20 = "2,0"  # Aircraft identification
    BDS_30 = "3,0"  # ACAS resolution advisory
    BDS_40 = "4,0"  # Selected vertical intention
    BDS_50 = "5,0"  # Track and turn report
    BDS_60 = "6,0"  # Heading and speed report
    BDS_44 = "4,4"  # Meteorological routine
    BDS_45 = "4,5"  # Meteorological hazard


class FlightStatus(IntEnum):
    """Mode S flight status field."""

    AIRBORNE = 0
    ON_GROUND = 1
    ALERT_AIRBORNE = 2
    ALERT_ON_GROUND = 3
    ALERT_SPI_AIRBORNE = 4
    ALERT_SPI_ON_GROUND = 5
    SPI_AIRBORNE = 6
    SPI_ON_GROUND = 7


class AltitudeSource(Enum):
    """Altitude source for Mode S replies."""

    BAROMETRIC = "baro"
    GNSS = "gnss"


@dataclass
class ModeSReply:
    """Mode S downlink reply message."""

    downlink_format: ModeSFormat
    icao_address: str
    timestamp: datetime

    # DF4/DF5/DF20/DF21 common fields
    flight_status: FlightStatus = FlightStatus.AIRBORNE
    altitude_ft: float = 0.0
    squawk: str = "1200"

    # DF11 specific
    capability: int = 0  # CA field

    # Comm-B (DF20/DF21) - BDS register data
    bds_code: Optional[BDSCode] = None
    bds_data: Optional[dict] = None


@dataclass
class EHSData:
    """Enhanced Surveillance (EHS) data from Mode S.

    Contains data from BDS 4,0, 5,0, and 6,0 registers.
    """

    timestamp: datetime
    icao_address: str

    # BDS 4,0 - Selected Vertical Intention
    mcp_selected_altitude_ft: Optional[float] = None  # MCP/FCU selected alt
    fms_selected_altitude_ft: Optional[float] = None  # FMS selected alt
    barometric_setting_mb: Optional[float] = None  # QNH setting
    vnav_mode: bool = False  # VNAV mode active
    alt_hold_mode: bool = False  # ALT HOLD active

    # BDS 5,0 - Track and Turn Report
    roll_angle_deg: Optional[float] = None  # Bank angle
    true_track_deg: Optional[float] = None  # True track angle
    ground_speed_kts: Optional[float] = None  # Ground speed
    track_rate_deg_s: Optional[float] = None  # Track angle rate
    true_airspeed_kts: Optional[float] = None  # True airspeed

    # BDS 6,0 - Heading and Speed Report
    magnetic_heading_deg: Optional[float] = None  # Magnetic heading
    indicated_airspeed_kts: Optional[float] = None  # IAS
    mach_number: Optional[float] = None  # Mach
    barometric_altitude_rate_fpm: Optional[float] = None  # Baro altitude rate
    inertial_vertical_velocity_fpm: Optional[float] = None  # IVV

    def has_bds40(self) -> bool:
        """Check if BDS 4,0 data is available."""
        return self.mcp_selected_altitude_ft is not None

    def has_bds50(self) -> bool:
        """Check if BDS 5,0 data is available."""
        return self.roll_angle_deg is not None

    def has_bds60(self) -> bool:
        """Check if BDS 6,0 data is available."""
        return self.magnetic_heading_deg is not None


@dataclass
class ModeSCapability:
    """Mode S transponder capability report (BDS 1,0)."""

    # Transponder level
    level: int = 5  # 1-5, higher = more capable

    # Capabilities
    tcas_operational: bool = True
    mode_s_subnetwork: bool = False
    adsb_out: bool = True

    # EHS registers available
    bds40_available: bool = True
    bds50_available: bool = True
    bds60_available: bool = True

    # Additional
    si_code: int = 0  # Surveillance identifier
    ii_code: int = 0  # Interrogator identifier


@dataclass
class ModeSTransponderConfig:
    """Configuration for Mode S transponder."""

    # Operating mode
    mode: TransponderMode = TransponderMode.TA_RA

    # ICAO address (24-bit)
    icao_address: str = "A00000"

    # Aircraft capability
    capability: ModeSCapability = field(default_factory=ModeSCapability)

    # Reply rates
    all_call_lockout_sec: float = 18.0  # Lockout after all-call reply
    surveillance_reply_delay_us: float = 128.0  # 128 microseconds

    # Altitude source
    altitude_source: AltitudeSource = AltitudeSource.BAROMETRIC

    # GNSS position available
    gnss_available: bool = True


class ModeSTransponder:
    """Mode S transponder simulation.

    Simulates Mode S transponder responses including:
    - Surveillance replies (DF4, DF5)
    - All-call replies (DF11)
    - Comm-B replies with EHS data (DF20, DF21)
    - Extended squitter (DF17) - delegated to ADS-B
    """

    def __init__(self, config: ModeSTransponderConfig):
        """Initialize Mode S transponder.

        Args:
            config: Transponder configuration
        """
        self.config = config
        self._mode = config.mode
        self._squawk = "1200"
        self._altitude_ft = 0.0
        self._on_ground = True
        self._alert = False
        self._spi = False  # IDENT

        # Aircraft state for EHS
        self._latitude = 0.0
        self._longitude = 0.0
        self._ground_speed_kts = 0.0
        self._true_track_deg = 0.0
        self._magnetic_heading_deg = 0.0
        self._indicated_airspeed_kts = 0.0
        self._mach = 0.0
        self._vertical_rate_fpm = 0.0
        self._roll_angle_deg = 0.0
        self._track_rate_deg_s = 0.0
        self._true_airspeed_kts = 0.0

        # FMS/autopilot state for BDS 4,0
        self._mcp_altitude_ft: Optional[float] = None
        self._fms_altitude_ft: Optional[float] = None
        self._baro_setting_mb = 1013.25
        self._vnav_mode = False
        self._alt_hold_mode = False

        # Lockout timers
        self._last_all_call: Optional[datetime] = None

    @property
    def icao_address(self) -> str:
        """Get ICAO address."""
        return self.config.icao_address

    def set_mode(self, mode: TransponderMode) -> None:
        """Set transponder operating mode.

        Args:
            mode: Operating mode
        """
        self._mode = mode

    def set_squawk(self, squawk: str) -> None:
        """Set squawk code.

        Args:
            squawk: 4-digit octal squawk code
        """
        if len(squawk) == 4 and all(c in "01234567" for c in squawk):
            self._squawk = squawk
            # Set alert on squawk change
            self._alert = True

    def set_altitude(self, altitude_ft: float) -> None:
        """Set current altitude.

        Args:
            altitude_ft: Altitude in feet
        """
        self._altitude_ft = altitude_ft

    def set_on_ground(self, on_ground: bool) -> None:
        """Set ground status.

        Args:
            on_ground: Whether on ground
        """
        self._on_ground = on_ground

    def activate_ident(self) -> None:
        """Activate IDENT (SPI) for 18 seconds."""
        self._spi = True

    def deactivate_ident(self) -> None:
        """Deactivate IDENT."""
        self._spi = False

    def update_flight_state(
        self,
        latitude: float,
        longitude: float,
        ground_speed_kts: float,
        true_track_deg: float,
        magnetic_heading_deg: float,
        indicated_airspeed_kts: float,
        mach: float,
        vertical_rate_fpm: float,
        roll_angle_deg: float = 0.0,
        track_rate_deg_s: float = 0.0,
        true_airspeed_kts: float = 0.0,
    ) -> None:
        """Update flight state for EHS data.

        Args:
            latitude: Current latitude
            longitude: Current longitude
            ground_speed_kts: Ground speed in knots
            true_track_deg: True track in degrees
            magnetic_heading_deg: Magnetic heading in degrees
            indicated_airspeed_kts: Indicated airspeed in knots
            mach: Mach number
            vertical_rate_fpm: Vertical rate in FPM
            roll_angle_deg: Roll/bank angle in degrees
            track_rate_deg_s: Track rate in degrees per second
            true_airspeed_kts: True airspeed in knots
        """
        self._latitude = latitude
        self._longitude = longitude
        self._ground_speed_kts = ground_speed_kts
        self._true_track_deg = true_track_deg
        self._magnetic_heading_deg = magnetic_heading_deg
        self._indicated_airspeed_kts = indicated_airspeed_kts
        self._mach = mach
        self._vertical_rate_fpm = vertical_rate_fpm
        self._roll_angle_deg = roll_angle_deg
        self._track_rate_deg_s = track_rate_deg_s
        self._true_airspeed_kts = true_airspeed_kts or indicated_airspeed_kts

    def update_fms_state(
        self,
        mcp_altitude_ft: Optional[float] = None,
        fms_altitude_ft: Optional[float] = None,
        baro_setting_mb: float = 1013.25,
        vnav_mode: bool = False,
        alt_hold_mode: bool = False,
    ) -> None:
        """Update FMS/autopilot state for BDS 4,0.

        Args:
            mcp_altitude_ft: MCP/FCU selected altitude
            fms_altitude_ft: FMS selected altitude
            baro_setting_mb: Barometric setting in millibars
            vnav_mode: VNAV mode active
            alt_hold_mode: ALT HOLD mode active
        """
        self._mcp_altitude_ft = mcp_altitude_ft
        self._fms_altitude_ft = fms_altitude_ft
        self._baro_setting_mb = baro_setting_mb
        self._vnav_mode = vnav_mode
        self._alt_hold_mode = alt_hold_mode

    def _get_flight_status(self) -> FlightStatus:
        """Calculate flight status field."""
        if self._alert and self._spi:
            return (
                FlightStatus.ALERT_SPI_ON_GROUND
                if self._on_ground
                else FlightStatus.ALERT_SPI_AIRBORNE
            )
        elif self._alert:
            return (
                FlightStatus.ALERT_ON_GROUND
                if self._on_ground
                else FlightStatus.ALERT_AIRBORNE
            )
        elif self._spi:
            return (
                FlightStatus.SPI_ON_GROUND
                if self._on_ground
                else FlightStatus.SPI_AIRBORNE
            )
        else:
            return (
                FlightStatus.ON_GROUND
                if self._on_ground
                else FlightStatus.AIRBORNE
            )

    def respond_surveillance_altitude(
        self,
        now: Optional[datetime] = None
    ) -> Optional[ModeSReply]:
        """Generate DF4 (surveillance, altitude) reply.

        Args:
            now: Current time

        Returns:
            DF4 reply or None if transponder off
        """
        if self._mode in (TransponderMode.OFF, TransponderMode.STANDBY):
            return None

        if now is None:
            now = datetime.now()

        return ModeSReply(
            downlink_format=ModeSFormat.DF4_ALTITUDE,
            icao_address=self.config.icao_address,
            timestamp=now,
            flight_status=self._get_flight_status(),
            altitude_ft=self._altitude_ft,
            squawk=self._squawk,
        )

    def respond_surveillance_identity(
        self,
        now: Optional[datetime] = None
    ) -> Optional[ModeSReply]:
        """Generate DF5 (surveillance, identity) reply.

        Args:
            now: Current time

        Returns:
            DF5 reply or None if transponder off
        """
        if self._mode in (TransponderMode.OFF, TransponderMode.STANDBY):
            return None

        if now is None:
            now = datetime.now()

        return ModeSReply(
            downlink_format=ModeSFormat.DF5_IDENTITY,
            icao_address=self.config.icao_address,
            timestamp=now,
            flight_status=self._get_flight_status(),
            altitude_ft=self._altitude_ft,
            squawk=self._squawk,
        )

    def respond_all_call(
        self,
        now: Optional[datetime] = None
    ) -> Optional[ModeSReply]:
        """Generate DF11 (all-call) reply.

        Args:
            now: Current time

        Returns:
            DF11 reply or None if locked out/off
        """
        if self._mode in (TransponderMode.OFF, TransponderMode.STANDBY):
            return None

        if now is None:
            now = datetime.now()

        # Check lockout
        if self._last_all_call is not None:
            elapsed = (now - self._last_all_call).total_seconds()
            if elapsed < self.config.all_call_lockout_sec:
                return None

        self._last_all_call = now

        return ModeSReply(
            downlink_format=ModeSFormat.DF11_ALL_CALL,
            icao_address=self.config.icao_address,
            timestamp=now,
            capability=self.config.capability.level,
        )

    def respond_comm_b_altitude(
        self,
        bds_code: BDSCode,
        now: Optional[datetime] = None
    ) -> Optional[ModeSReply]:
        """Generate DF20 (Comm-B, altitude) reply with EHS data.

        Args:
            bds_code: Requested BDS register
            now: Current time

        Returns:
            DF20 reply with BDS data
        """
        if self._mode in (TransponderMode.OFF, TransponderMode.STANDBY):
            return None

        if now is None:
            now = datetime.now()

        bds_data = self._get_bds_data(bds_code)
        if bds_data is None:
            return None

        return ModeSReply(
            downlink_format=ModeSFormat.DF20_COMM_B_ALT,
            icao_address=self.config.icao_address,
            timestamp=now,
            flight_status=self._get_flight_status(),
            altitude_ft=self._altitude_ft,
            squawk=self._squawk,
            bds_code=bds_code,
            bds_data=bds_data,
        )

    def respond_comm_b_identity(
        self,
        bds_code: BDSCode,
        now: Optional[datetime] = None
    ) -> Optional[ModeSReply]:
        """Generate DF21 (Comm-B, identity) reply with EHS data.

        Args:
            bds_code: Requested BDS register
            now: Current time

        Returns:
            DF21 reply with BDS data
        """
        if self._mode in (TransponderMode.OFF, TransponderMode.STANDBY):
            return None

        if now is None:
            now = datetime.now()

        bds_data = self._get_bds_data(bds_code)
        if bds_data is None:
            return None

        return ModeSReply(
            downlink_format=ModeSFormat.DF21_COMM_B_ID,
            icao_address=self.config.icao_address,
            timestamp=now,
            flight_status=self._get_flight_status(),
            altitude_ft=self._altitude_ft,
            squawk=self._squawk,
            bds_code=bds_code,
            bds_data=bds_data,
        )

    def _get_bds_data(self, bds_code: BDSCode) -> Optional[dict]:
        """Get BDS register data.

        Args:
            bds_code: BDS register code

        Returns:
            Dictionary with register data
        """
        if bds_code == BDSCode.BDS_10:
            return {
                "level": self.config.capability.level,
                "tcas": self.config.capability.tcas_operational,
                "adsb": self.config.capability.adsb_out,
            }

        elif bds_code == BDSCode.BDS_40:
            if not self.config.capability.bds40_available:
                return None
            return {
                "mcp_altitude_ft": self._mcp_altitude_ft,
                "fms_altitude_ft": self._fms_altitude_ft,
                "baro_setting_mb": self._baro_setting_mb,
                "vnav_mode": self._vnav_mode,
                "alt_hold_mode": self._alt_hold_mode,
            }

        elif bds_code == BDSCode.BDS_50:
            if not self.config.capability.bds50_available:
                return None
            return {
                "roll_angle_deg": self._roll_angle_deg,
                "true_track_deg": self._true_track_deg,
                "ground_speed_kts": self._ground_speed_kts,
                "track_rate_deg_s": self._track_rate_deg_s,
                "true_airspeed_kts": self._true_airspeed_kts,
            }

        elif bds_code == BDSCode.BDS_60:
            if not self.config.capability.bds60_available:
                return None
            return {
                "magnetic_heading_deg": self._magnetic_heading_deg,
                "indicated_airspeed_kts": self._indicated_airspeed_kts,
                "mach": self._mach,
                "vertical_rate_fpm": self._vertical_rate_fpm,
            }

        return None

    def get_ehs_data(self, now: Optional[datetime] = None) -> EHSData:
        """Get current EHS data snapshot.

        Args:
            now: Timestamp for data

        Returns:
            EHSData with current values
        """
        if now is None:
            now = datetime.now()

        return EHSData(
            timestamp=now,
            icao_address=self.config.icao_address,
            # BDS 4,0
            mcp_selected_altitude_ft=self._mcp_altitude_ft,
            fms_selected_altitude_ft=self._fms_altitude_ft,
            barometric_setting_mb=self._baro_setting_mb,
            vnav_mode=self._vnav_mode,
            alt_hold_mode=self._alt_hold_mode,
            # BDS 5,0
            roll_angle_deg=self._roll_angle_deg,
            true_track_deg=self._true_track_deg,
            ground_speed_kts=self._ground_speed_kts,
            track_rate_deg_s=self._track_rate_deg_s,
            true_airspeed_kts=self._true_airspeed_kts,
            # BDS 6,0
            magnetic_heading_deg=self._magnetic_heading_deg,
            indicated_airspeed_kts=self._indicated_airspeed_kts,
            mach_number=self._mach,
            barometric_altitude_rate_fpm=self._vertical_rate_fpm,
            inertial_vertical_velocity_fpm=self._vertical_rate_fpm,
        )

    def get_status(self) -> dict:
        """Get transponder status summary.

        Returns:
            Dictionary with status information
        """
        return {
            "icao": self.config.icao_address,
            "mode": self._mode.value,
            "squawk": self._squawk,
            "altitude_ft": self._altitude_ft,
            "on_ground": self._on_ground,
            "alert": self._alert,
            "spi": self._spi,
            "flight_status": self._get_flight_status().name,
        }


@dataclass
class ModeSInterrogator:
    """Mode S ground interrogator simulation.

    Simulates Mode S radar interrogator capable of:
    - Surveillance interrogations (UF4, UF5)
    - All-call interrogations (UF11)
    - Comm-A interrogations for EHS (UF20, UF21)
    """

    interrogator_id: int = 0  # II code (0-15)
    surveillance_id: int = 0  # SI code

    # Interrogation rates
    surveillance_rate_hz: float = 4.0  # Typical SSR rotation rate
    ehs_rate_hz: float = 1.0  # EHS interrogation rate

    # Targets being tracked
    _targets: dict[str, dict] = field(default_factory=dict)

    def interrogate_surveillance(
        self,
        transponder: ModeSTransponder,
        altitude: bool = True,
        now: Optional[datetime] = None
    ) -> Optional[ModeSReply]:
        """Send surveillance interrogation.

        Args:
            transponder: Target transponder
            altitude: True for DF4 (altitude), False for DF5 (identity)
            now: Current time

        Returns:
            Transponder reply
        """
        if altitude:
            return transponder.respond_surveillance_altitude(now)
        else:
            return transponder.respond_surveillance_identity(now)

    def interrogate_all_call(
        self,
        transponder: ModeSTransponder,
        now: Optional[datetime] = None
    ) -> Optional[ModeSReply]:
        """Send all-call interrogation for acquisition.

        Args:
            transponder: Target transponder
            now: Current time

        Returns:
            Transponder reply (if not locked out)
        """
        return transponder.respond_all_call(now)

    def interrogate_ehs(
        self,
        transponder: ModeSTransponder,
        bds_code: BDSCode,
        now: Optional[datetime] = None
    ) -> Optional[ModeSReply]:
        """Send Comm-A interrogation for EHS data.

        Args:
            transponder: Target transponder
            bds_code: Requested BDS register
            now: Current time

        Returns:
            Transponder reply with BDS data
        """
        # Alternate between DF20 and DF21
        return transponder.respond_comm_b_altitude(bds_code, now)

    def interrogate_all_ehs(
        self,
        transponder: ModeSTransponder,
        now: Optional[datetime] = None
    ) -> list[ModeSReply]:
        """Interrogate all EHS registers.

        Args:
            transponder: Target transponder
            now: Current time

        Returns:
            List of replies for BDS 4,0, 5,0, and 6,0
        """
        replies: list[ModeSReply] = []

        for bds in [BDSCode.BDS_40, BDSCode.BDS_50, BDSCode.BDS_60]:
            reply = self.interrogate_ehs(transponder, bds, now)
            if reply is not None:
                replies.append(reply)

        return replies

    def track_target(self, icao: str, reply: ModeSReply) -> None:
        """Update target tracking from reply.

        Args:
            icao: Target ICAO address
            reply: Mode S reply
        """
        if icao not in self._targets:
            self._targets[icao] = {
                "first_seen": reply.timestamp,
                "squawk": reply.squawk,
                "altitude_ft": reply.altitude_ft,
                "flight_status": reply.flight_status,
                "ehs_data": {},
            }

        target = self._targets[icao]
        target["last_seen"] = reply.timestamp
        target["squawk"] = reply.squawk
        target["altitude_ft"] = reply.altitude_ft
        target["flight_status"] = reply.flight_status

        if reply.bds_code and reply.bds_data:
            target["ehs_data"][reply.bds_code.value] = reply.bds_data

    def get_tracked_targets(self) -> dict[str, dict]:
        """Get all tracked targets.

        Returns:
            Dictionary of tracked targets
        """
        return self._targets.copy()


# Factory functions

def create_mode_s_transponder(
    icao_address: str,
    squawk: str = "1200",
    mode: TransponderMode = TransponderMode.TA_RA,
) -> ModeSTransponder:
    """Create a Mode S transponder.

    Args:
        icao_address: 24-bit ICAO address (hex)
        squawk: Initial squawk code
        mode: Operating mode

    Returns:
        Configured Mode S transponder
    """
    config = ModeSTransponderConfig(
        mode=mode,
        icao_address=icao_address,
    )
    xpdr = ModeSTransponder(config)
    xpdr.set_squawk(squawk)
    return xpdr


def create_mode_s_interrogator(
    interrogator_id: int = 0,
    surveillance_id: int = 0,
) -> ModeSInterrogator:
    """Create a Mode S interrogator.

    Args:
        interrogator_id: Interrogator identifier (II code)
        surveillance_id: Surveillance identifier (SI code)

    Returns:
        Configured Mode S interrogator
    """
    return ModeSInterrogator(
        interrogator_id=interrogator_id,
        surveillance_id=surveillance_id,
    )


def encode_altitude_mode_c(altitude_ft: float) -> int:
    """Encode altitude for Mode C/S reply.

    Uses Gillham code with 100-foot resolution.

    Args:
        altitude_ft: Altitude in feet

    Returns:
        13-bit encoded altitude
    """
    # Round to nearest 100 feet
    alt_100 = round(altitude_ft / 100) * 100

    # Mode C range is -1000 to 126,750 feet
    if alt_100 < -1000:
        alt_100 = -1000
    elif alt_100 > 126750:
        alt_100 = 126750

    # Convert to code
    n = int((alt_100 + 1000) / 100)

    # Gray code conversion (simplified)
    return n ^ (n >> 1)


def decode_altitude_mode_c(code: int) -> float:
    """Decode Mode C altitude.

    Args:
        code: 13-bit Gillham code

    Returns:
        Altitude in feet
    """
    # Gray to binary conversion
    n = code
    mask = n >> 1
    while mask:
        n ^= mask
        mask >>= 1

    return (n * 100) - 1000


def squawk_to_mode_a(squawk: str) -> int:
    """Convert squawk string to Mode A code.

    Args:
        squawk: 4-digit octal squawk

    Returns:
        12-bit Mode A code
    """
    return int(squawk, 8)


def mode_a_to_squawk(code: int) -> str:
    """Convert Mode A code to squawk string.

    Args:
        code: 12-bit Mode A code

    Returns:
        4-digit octal squawk
    """
    return f"{code:04o}"
