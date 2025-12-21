"""Surveillance systems for air traffic simulation.

This package provides realistic simulation of aviation surveillance
systems including ADS-B, Mode S, primary/secondary radar, and
multilateration.

Modules:
    ads_b: ADS-B Out and ADS-B In simulation (DO-260B)
    mode_s: Mode S transponder and Enhanced Surveillance
    radar: Primary and Secondary Surveillance Radar
    mlat: Multilateration ground-based surveillance
    fusion: Multi-sensor track fusion and correlation

References:
    - 14 CFR 91.225/91.227 - ADS-B Out requirements
    - DO-260B - ADS-B MOPS
    - ICAO Annex 10 Vol IV - Surveillance radar
    - EUROCAE ED-116 - Mode S Enhanced Surveillance
"""

from atcsim.surveillance.ads_b import (
    ADSBTransponder,
    ADSBReceiver,
    ADSBMessage,
    ADSBMessageType,
    EmitterCategory,
    SIL,
    SDA,
    NIC,
    NAC,
    create_adsb_transponder,
    create_adsb_receiver,
)

from atcsim.surveillance.mode_s import (
    ModeSTransponder,
    ModeSInterrogator,
    ModeSReply,
    EHSData,
    TransponderMode,
    ModeSFormat,
    BDSCode,
    FlightStatus,
    create_mode_s_transponder,
    create_mode_s_interrogator,
)

from atcsim.surveillance.radar import (
    SurveillanceRadar,
    RadarConfig,
    RadarReturn,
    RadarTrack,
    RadarType,
    SSRMode,
    TargetType,
    create_terminal_radar,
    create_enroute_radar,
    create_par_radar,
    create_ssr_only_radar,
)

from atcsim.surveillance.mlat import (
    MLATSystem,
    MLATReceiver,
    MLATPosition,
    MLATTrack,
    MLATMode,
    ReceiverStatus,
    create_mlat_receiver,
    create_surface_mlat_system,
    create_wide_area_mlat_system,
    create_airport_mlat_network,
)

from atcsim.surveillance.fusion import (
    SensorFusion,
    SensorReport,
    FusedTrack,
    SensorType,
    TrackSource,
    TrackQuality,
    IntegrityLevel,
    create_sensor_fusion,
    create_adsb_report,
    create_radar_report,
    create_mlat_report,
)
from atcsim.surveillance.manager import (
    SurveillanceManager,
    SurveillanceStatus,
    SensorHealth,
    create_surveillance_manager,
)

__all__ = [
    # ADS-B
    "ADSBTransponder",
    "ADSBReceiver",
    "ADSBMessage",
    "ADSBMessageType",
    "EmitterCategory",
    "SIL",
    "SDA",
    "NIC",
    "NAC",
    "create_adsb_transponder",
    "create_adsb_receiver",
    # Mode S
    "ModeSTransponder",
    "ModeSInterrogator",
    "ModeSReply",
    "EHSData",
    "TransponderMode",
    "ModeSFormat",
    "BDSCode",
    "FlightStatus",
    "create_mode_s_transponder",
    "create_mode_s_interrogator",
    # Radar
    "SurveillanceRadar",
    "RadarConfig",
    "RadarReturn",
    "RadarTrack",
    "RadarType",
    "SSRMode",
    "TargetType",
    "create_terminal_radar",
    "create_enroute_radar",
    "create_par_radar",
    "create_ssr_only_radar",
    # MLAT
    "MLATSystem",
    "MLATReceiver",
    "MLATPosition",
    "MLATTrack",
    "MLATMode",
    "ReceiverStatus",
    "create_mlat_receiver",
    "create_surface_mlat_system",
    "create_wide_area_mlat_system",
    "create_airport_mlat_network",
    # Fusion
    "SensorFusion",
    "SensorReport",
    "FusedTrack",
    "SensorType",
    "TrackSource",
    "TrackQuality",
    "IntegrityLevel",
    "create_sensor_fusion",
    "create_adsb_report",
    "create_radar_report",
    "create_mlat_report",
    # Surveillance Manager
    "SurveillanceManager",
    "SurveillanceStatus",
    "SensorHealth",
    "create_surveillance_manager",
]
