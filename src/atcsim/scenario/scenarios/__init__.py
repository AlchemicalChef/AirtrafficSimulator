"""
Pre-defined scenario modules.

Contains sample scenarios for testing and demonstration.
"""

from atcsim.scenario.scenarios.phl_nyc_traffic import (
    create_phl_nyc_scenario,
    create_phl_hub_scenario,
    PHL_NYC_FLIGHTS,
    PHL_DOMESTIC_FLIGHTS,
)
from atcsim.scenario.scenarios.nyc_traffic import (
    create_n90_scenario,
    create_jfk_hub_scenario,
    create_ewr_hub_scenario,
    create_lga_shuttle_scenario,
    JFK_HUB_FLIGHTS,
    LGA_FLIGHTS,
    EWR_HUB_FLIGHTS,
    TEB_FLIGHTS,
)
from atcsim.scenario.scenarios.midwest_traffic import (
    create_midwest_scenario,
    create_dtw_hub_scenario,
    create_great_lakes_corridor,
    DTW_HUB_FLIGHTS,
    CLE_HUB_FLIGHTS,
    PIT_FLIGHTS,
    IND_FLIGHTS,
    CMH_FLIGHTS,
    BUF_FLIGHTS,
    INTER_TRACON_FLIGHTS,
    EAST_COAST_CONNECTORS,
)

__all__ = [
    # PHL/NYC scenarios
    "create_phl_nyc_scenario",
    "create_phl_hub_scenario",
    "PHL_NYC_FLIGHTS",
    "PHL_DOMESTIC_FLIGHTS",
    # N90 (NYC TRACON) scenarios
    "create_n90_scenario",
    "create_jfk_hub_scenario",
    "create_ewr_hub_scenario",
    "create_lga_shuttle_scenario",
    "JFK_HUB_FLIGHTS",
    "LGA_FLIGHTS",
    "EWR_HUB_FLIGHTS",
    "TEB_FLIGHTS",
    # Midwest scenarios
    "create_midwest_scenario",
    "create_dtw_hub_scenario",
    "create_great_lakes_corridor",
    "DTW_HUB_FLIGHTS",
    "CLE_HUB_FLIGHTS",
    "PIT_FLIGHTS",
    "IND_FLIGHTS",
    "CMH_FLIGHTS",
    "BUF_FLIGHTS",
    "INTER_TRACON_FLIGHTS",
    "EAST_COAST_CONNECTORS",
]
