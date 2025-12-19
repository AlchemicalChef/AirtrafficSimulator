"""
Ground operations constants.

Centralizes magic numbers from coordinators.py and related ground service modules.
"""

# =============================================================================
# FUELING CONSTANTS
# =============================================================================

# Fuel density
FUEL_DENSITY_LBS_PER_GAL = 6.7  # JET-A density

# Fuel flow rates (gallons per minute)
HYDRANT_FLOW_RATE_GPM = 1000  # Hydrant fueling
TRUCK_FLOW_RATE_GPM = 800  # Fuel truck

# Fueling time additions (minutes)
FUELING_HOOKUP_MINUTES = 5.0  # Hookup and disconnect time


# =============================================================================
# BAGGAGE HANDLING CONSTANTS
# =============================================================================

# Baggage handling rates (bags per minute)
BAGGAGE_UNLOAD_RATE_PER_MIN = 30
BAGGAGE_LOAD_RATE_PER_MIN = 25

# Setup time (minutes)
BAGGAGE_SETUP_MINUTES = 5.0


# =============================================================================
# CATERING CONSTANTS
# =============================================================================

# Base catering times by service level (minutes)
CATERING_NONE_MINUTES = 0.0
CATERING_TRASH_ONLY_MINUTES = 5.0
CATERING_SNACK_MINUTES = 10.0
CATERING_STANDARD_MINUTES = 15.0
CATERING_FULL_MINUTES = 25.0

# International catering multiplier
INTERNATIONAL_CATERING_FACTOR = 1.3


# =============================================================================
# FLIGHT DURATION THRESHOLDS (minutes)
# =============================================================================

SNACK_SERVICE_THRESHOLD_MIN = 60
STANDARD_SERVICE_THRESHOLD_MIN = 120
FULL_SERVICE_THRESHOLD_MIN = 300
