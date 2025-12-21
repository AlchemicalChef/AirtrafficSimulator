"""Voice communications simulation for air traffic control.

This package provides realistic simulation of aviation radio
communications including frequency management, transmission timing,
readback validation, and communication failures.

Modules:
    frequency: Radio frequency management and tuning
    transmission: Radio transmission simulation
    readback: Readback/hearback validation
    phraseology: Standard ATC phraseology
    comm_failures: Stuck mic, NORDO, and interference

References:
    - FAA 7110.65 Chapter 2 - General Control
    - AIM Chapter 4 - Air Traffic Control
    - ICAO Doc 4444 - PANS-ATM
    - ICAO Doc 9432 - Manual of Radiotelephony
"""

from atcsim.voice.frequency import (
    RadioFrequency,
    FrequencyType,
    FrequencyManager,
    create_frequency,
    create_frequency_manager,
)

from atcsim.voice.transmission import (
    Transmission,
    TransmissionType,
    TransmissionStatus,
    RadioChannel,
    create_radio_channel,
)

from atcsim.voice.readback import (
    ReadbackValidator,
    ReadbackRecord,
    ReadbackError,
    ReadbackStatus,
    ReadbackItem,
    create_readback_validator,
)

from atcsim.voice.comm_failures import (
    # Core failure types and status
    CommFailureType,
    CommStatus,
    NORDOProcedure,
    StuckMicDetector,
    NORDOHandler,
    CommFailureManager,
    create_stuck_mic_detector,
    create_nordo_handler,
    create_comm_failure_manager,
    # Heterodyne interference
    HeterodyneCategory,
    HeterodyneEvent,
    HeterodyneCalculator,
    HeterodyneDetector,
    create_heterodyne_detector,
    # Signal degradation
    DegradationType,
    SignalQualityState,
    SignalDegradationTracker,
    create_signal_degradation_tracker,
    # Frequency errors
    FrequencyErrorType,
    FrequencyErrorEvent,
    FrequencyErrorDetector,
    create_frequency_error_detector,
    # Audio/squelch malfunctions
    SquelchMalfunctionType,
    AudioQualityState,
    AudioQualityTracker,
    create_audio_quality_tracker,
    # Weather effects
    WeatherCommEffect,
    WeatherEffectsState,
    WeatherEffectsCalculator,
    create_weather_effects_calculator,
    # ATC facility failures
    FacilityFailureType,
    FacilityStatus,
    FacilityStatusTracker,
    create_facility_status_tracker,
    # Human factors
    HumanFactorType,
    HumanFactorsState,
    HumanFactorsTracker,
    create_human_factors_tracker,
    # PTT malfunctions
    PTTMalfunctionType,
    PTTMalfunctionState,
    PTTMalfunctionTracker,
    create_ptt_malfunction_tracker,
)

from atcsim.voice.propagation import (
    # Propagation issues
    PropagationIssue,
    PropagationQuality,
    PropagationPath,
    # Terrain
    SimpleTerrain,
    # Calculators and analyzers
    PropagationCalculator,
    TerrainPropagationAnalyzer,
    # Events and tracking
    PropagationEvent,
    PropagationTracker,
    # Factory functions
    create_propagation_analyzer,
    create_propagation_tracker,
)
from atcsim.voice.manager import (
    VoiceManager,
    VoiceCommData,
    VoiceCommStats,
    create_voice_manager,
)
from atcsim.voice.phraseology import (
    # Enum
    PhraseologyType,
    # Formatting functions
    format_callsign,
    format_numbers,
    format_altitude,
    format_heading,
    format_frequency,
    format_runway,
    # Clearance generation
    clearance_ifr,
    clearance_taxi,
    clearance_takeoff,
    clearance_landing,
    clearance_option,
    clearance_approach,
    # Instruction generation
    instruction_altitude,
    instruction_heading,
    instruction_speed,
    instruction_frequency,
    instruction_hold_short,
    instruction_line_up_wait,
    instruction_cross_runway,
    # Traffic advisories
    traffic_advisory,
    traffic_in_sight_response,
    traffic_not_in_sight_response,
    # Holding
    holding_instructions,
    expect_further_clearance,
    # Emergency
    emergency_declare,
    emergency_acknowledge,
    pan_pan,
    # Pilot responses
    pilot_readback_altitude,
    pilot_readback_heading,
    pilot_readback_frequency,
    pilot_wilco,
    pilot_roger,
    pilot_unable,
    # Corrections
    correction,
    say_again,
    read_back,
)

__all__ = [
    # Frequency
    "RadioFrequency",
    "FrequencyType",
    "FrequencyManager",
    "create_frequency",
    "create_frequency_manager",
    # Transmission
    "Transmission",
    "TransmissionType",
    "TransmissionStatus",
    "RadioChannel",
    "create_radio_channel",
    # Readback
    "ReadbackValidator",
    "ReadbackRecord",
    "ReadbackError",
    "ReadbackStatus",
    "ReadbackItem",
    "create_readback_validator",
    # Comm Failures - Core
    "CommFailureType",
    "CommStatus",
    "NORDOProcedure",
    "StuckMicDetector",
    "NORDOHandler",
    "CommFailureManager",
    "create_stuck_mic_detector",
    "create_nordo_handler",
    "create_comm_failure_manager",
    # Heterodyne Interference
    "HeterodyneCategory",
    "HeterodyneEvent",
    "HeterodyneCalculator",
    "HeterodyneDetector",
    "create_heterodyne_detector",
    # Signal Degradation
    "DegradationType",
    "SignalQualityState",
    "SignalDegradationTracker",
    "create_signal_degradation_tracker",
    # Frequency Errors
    "FrequencyErrorType",
    "FrequencyErrorEvent",
    "FrequencyErrorDetector",
    "create_frequency_error_detector",
    # Audio/Squelch Malfunctions
    "SquelchMalfunctionType",
    "AudioQualityState",
    "AudioQualityTracker",
    "create_audio_quality_tracker",
    # Weather Effects
    "WeatherCommEffect",
    "WeatherEffectsState",
    "WeatherEffectsCalculator",
    "create_weather_effects_calculator",
    # ATC Facility Failures
    "FacilityFailureType",
    "FacilityStatus",
    "FacilityStatusTracker",
    "create_facility_status_tracker",
    # Human Factors
    "HumanFactorType",
    "HumanFactorsState",
    "HumanFactorsTracker",
    "create_human_factors_tracker",
    # PTT Malfunctions
    "PTTMalfunctionType",
    "PTTMalfunctionState",
    "PTTMalfunctionTracker",
    "create_ptt_malfunction_tracker",
    # Propagation Analysis
    "PropagationIssue",
    "PropagationQuality",
    "PropagationPath",
    "SimpleTerrain",
    "PropagationCalculator",
    "TerrainPropagationAnalyzer",
    "PropagationEvent",
    "PropagationTracker",
    "create_propagation_analyzer",
    "create_propagation_tracker",
    # Voice Manager
    "VoiceManager",
    "VoiceCommData",
    "VoiceCommStats",
    "create_voice_manager",
    # Phraseology - Enum
    "PhraseologyType",
    # Phraseology - Formatting
    "format_callsign",
    "format_numbers",
    "format_altitude",
    "format_heading",
    "format_frequency",
    "format_runway",
    # Phraseology - Clearances
    "clearance_ifr",
    "clearance_taxi",
    "clearance_takeoff",
    "clearance_landing",
    "clearance_option",
    "clearance_approach",
    # Phraseology - Instructions
    "instruction_altitude",
    "instruction_heading",
    "instruction_speed",
    "instruction_frequency",
    "instruction_hold_short",
    "instruction_line_up_wait",
    "instruction_cross_runway",
    # Phraseology - Traffic
    "traffic_advisory",
    "traffic_in_sight_response",
    "traffic_not_in_sight_response",
    # Phraseology - Holding
    "holding_instructions",
    "expect_further_clearance",
    # Phraseology - Emergency
    "emergency_declare",
    "emergency_acknowledge",
    "pan_pan",
    # Phraseology - Pilot Responses
    "pilot_readback_altitude",
    "pilot_readback_heading",
    "pilot_readback_frequency",
    "pilot_wilco",
    "pilot_roger",
    "pilot_unable",
    # Phraseology - Corrections
    "correction",
    "say_again",
    "read_back",
]
