"""
ATC separation and conflict detection constants.

Centralizes magic numbers from separation.py, controller.py, and related modules.
Based on FAA Order 7110.65 Air Traffic Control.
"""

# =============================================================================
# SEPARATION STANDARDS
# =============================================================================

# Radar separation requirements (nm)
TERMINAL_LATERAL_NM = 3.0  # Within 40nm of radar antenna
ENROUTE_LATERAL_NM = 5.0  # Beyond 40nm of radar antenna

# Terminal area radius
TERMINAL_RADIUS_NM = 40.0  # Distance from antenna for terminal separation

# RVSM (Reduced Vertical Separation Minimum) altitude bounds (ft)
RVSM_FLOOR_FT = 29000  # FL290
RVSM_CEILING_FT = 41000  # FL410

# Standard vertical separation (ft)
STANDARD_VERTICAL_FT = 1000
NON_RVSM_VERTICAL_FT = 2000  # Above FL290, non-RVSM equipped


# =============================================================================
# CONFLICT DETECTION THRESHOLDS
# =============================================================================

# Prediction parameters (seconds)
PREDICTION_HORIZON_SEC = 300  # 5 minute lookahead
PREDICTION_STEP_SEC = 10  # Time step for discrete prediction
CONFLICT_ALERT_TIME_SEC = 120  # Alert 2 minutes before conflict

# Conflict severity time thresholds (seconds)
CONFLICT_WARNING_SEC = 60  # Loss of separation imminent
CONFLICT_CAUTION_SEC = 120  # May become loss of separation
CONFLICT_ADVISORY_SEC = 300  # Monitor situation


# =============================================================================
# WORKLOAD CALCULATION WEIGHTS
# =============================================================================

WORKLOAD_AIRCRAFT_WEIGHT = 3.0
WORKLOAD_CONFLICT_WEIGHT = 10.0
WORKLOAD_HANDOFF_WEIGHT = 2.0
WORKLOAD_COMM_WEIGHT = 5.0

# Workload thresholds (aircraft count)
WORKLOAD_LOW_THRESHOLD = 5
WORKLOAD_MODERATE_THRESHOLD = 10
WORKLOAD_HIGH_THRESHOLD = 15
